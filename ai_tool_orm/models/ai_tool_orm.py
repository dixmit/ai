# Copyright 2026 Dixmit
# Copyright 2026 ForgeFlow
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import datetime
import io
import logging
from collections import namedtuple
from contextlib import contextmanager
from decimal import Decimal

from lxml import etree
from psycopg2 import IntegrityError

from odoo import Command, api, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tools import html2plaintext, mute_logger
from odoo.tools.safe_eval import safe_eval

# Importing the test framework in a running server logs an error: mute it.
with mute_logger("odoo.tests.common"):
    from odoo.tests.form import Form, O2MForm

try:
    from pdfminer.high_level import extract_text
except ImportError:
    extract_text = None

_logger = logging.getLogger(__name__)

# Characters of the text of each attached file in an answer.
MAX_FILE_TEXT = 20000
# Records one call may return, and may change.
DEFAULT_LIMIT = 50
MAX_LIMIT = 200
MAX_BATCH = 50
MAX_FIELDS = 40
# Longest text of a field in an answer.
MAX_TEXT = 2000

OPERATIONS = {"read": "read", "create": "create", "write": "write", "unlink": "unlink"}
DOMAIN_OPERATORS = {
    "=",
    "!=",
    "<",
    ">",
    "<=",
    ">=",
    "=?",
    "like",
    "not like",
    "ilike",
    "not ilike",
    "=like",
    "=ilike",
    "in",
    "not in",
    "child_of",
    "parent_of",
}
DOMAIN_LOGIC = {"&", "|", "!"}
SCALARS = (str, int, float, bool, type(None))
# Types the tools never move: heavy or too complex to be told in a few words.
HIDDEN_TYPES = {"binary", "properties", "properties_definition", "json"}
RELATIONAL = {"many2one", "one2many", "many2many"}

# What a tool with settings is limited to, on top of everything else: the only
# fields it may use (None: all of those the person may use), the domain every
# record it reaches must match, and the most records it returns.
# For an aggregate it also has the fields it may measure (None: any number), the
# functions it may use and the fewest records a group needs to be shown.
# For a form it also says whether the buttons of the screen may be pressed.
Scope = namedtuple(
    "Scope",
    [
        "fields",
        "domain",
        "limit",
        "measures",
        "functions",
        "min_group",
        "buttons",
        "attachments",
        "messages",
    ],
    defaults=(None, None, 0, False, False, False),
)
# What a person does on the lines of a form, and what it needs on their model.
LINE_OPERATIONS = {"add": "create", "edit": "write", "remove": "unlink"}
FUNCTIONS = ("sum", "avg", "min", "max")
GRANULARITIES = ("day", "week", "month", "quarter", "year")
MEASURE_TYPES = ("integer", "float", "monetary")
MAX_GROUPS = 3


class AiToolOrm(models.AbstractModel):
    """What the tools of this module share: which models and fields the person may
    reach through them, and how the values go in and out."""

    _name = "ai.tool.orm"
    _description = "AI Tool ORM Helper"

    # ------------------------------------------------------------------
    # Models and fields
    # ------------------------------------------------------------------

    @api.model
    def _orm_model(self, model_name, operation="read"):
        """The model, if the tools may do ``operation`` on it for this person."""
        # Unknown and hidden models look the same: the name tells nothing.
        unknown = UserError(self.env._("There is no model called %s.", model_name))
        if not isinstance(model_name, str) or model_name not in self.env:
            raise unknown
        model = self.env[model_name]
        if model._abstract or model._transient or not model._auto:
            raise unknown
        restrictions = self.env["ai.tool.orm.restriction"]
        level = restrictions._model_level(model_name)
        if level == "none":
            raise unknown
        if operation != "read" and level == "read":
            raise UserError(
                self.env._("The model %s may only be read by the tools.", model_name)
            )
        model.check_access(OPERATIONS[operation])
        return model

    @api.model
    def _orm_fields(self, model, operation="read", scope=None):
        """The fields of ``model`` the person may use for ``operation``, with their
        description. For ``write`` it leaves out what cannot be written. A ``scope``
        narrows them to the fields it lists."""
        restrictions = self.env["ai.tool.orm.restriction"]
        wanted = ["string", "type", "required", "readonly", "relation", "selection"]
        wanted += ["help", "sortable", "groupable", "searchable", "store"]
        result = {}
        for name, info in model.fields_get(attributes=wanted).items():
            if info["type"] in HIDDEN_TYPES:
                continue
            if scope and scope.fields is not None and name not in scope.fields:
                continue
            level = restrictions._field_level(model._name, name)
            if level == "none" or (operation != "read" and level != "full"):
                continue
            if operation != "read":
                if info["type"] == "one2many":
                    continue
                # readonly es cosa de la interfaz: se admite si la herramienta
                # incluye el campo de forma explícita
                listed = scope is not None and scope.fields is not None
                if info.get("readonly") and not listed:
                    continue
            result[name] = info
        return result

    @api.model
    def _orm_selected_fields(self, model, names, scope=None):
        """The fields asked for, checked; ``id`` and the name when none are (and
        the fields of the scope, when there is one)."""
        available = self._orm_fields(model, scope=scope)
        if not names:
            names = ["id", "display_name"]
            if scope:
                names += list(available)[:MAX_FIELDS]
        if not isinstance(names, list) or len(names) > MAX_FIELDS:
            raise UserError(
                self.env._("fields must be a list of at most %s names.", MAX_FIELDS)
            )
        result = []
        for name in names:
            if name in ("id", "display_name") or name in available:
                result.append(name)
            else:
                raise UserError(self._unknown_field(model, name, available))
        return result

    def _unknown_field(self, model, name, available):
        return self.env._(
            "The field %(field)s is not available on %(model)s. Fields: %(fields)s",
            field=name,
            model=model._name,
            fields=", ".join(sorted(available)),
        )

    # ------------------------------------------------------------------
    # Domains
    # ------------------------------------------------------------------

    @api.model
    def _clean_domain(self, model, domain, scope=None):
        """The domain, if everything in it is allowed: fields the person may use,
        known operators, plain values."""
        if domain in (None, False):
            return []
        if not isinstance(domain, list):
            raise UserError(self.env._("The domain must be a list."))
        for item in domain:
            if isinstance(item, str):
                if item not in DOMAIN_LOGIC:
                    raise UserError(
                        self.env._("%s is not a logical operator of a domain.", item)
                    )
                continue
            if not isinstance(item, list | tuple) or len(item) != 3:
                raise UserError(
                    self.env._("Each condition must be [field, operator, value].")
                )
            path, operator, value = item
            if operator not in DOMAIN_OPERATORS:
                raise UserError(self.env._("The operator %s is not allowed.", operator))
            self._check_path(model, path, scope)
            values = value if isinstance(value, list) else [value]
            if not all(isinstance(each, SCALARS) for each in values):
                raise UserError(
                    self.env._("The value of %s must be plain values.", path)
                )
        return domain

    def _check_path(self, model, path, scope=None):
        """Every field of a path such as ``partner_id.country_id.code`` is allowed.
        With a scope only its own fields, not what is behind them."""
        if not isinstance(path, str) or not path:
            raise UserError(self.env._("A condition needs a field."))
        current = model
        parts = path.split(".")
        if scope and scope.fields is not None and len(parts) > 1:
            raise UserError(self.env._("%s cannot go through relations.", path))
        for index, name in enumerate(parts):
            available = self._orm_fields(current, scope=scope)
            if name == "id" and index == len(parts) - 1:
                return
            if name not in available:
                raise UserError(self._unknown_field(current, name, available))
            if index < len(parts) - 1:
                info = available[name]
                if info["type"] not in RELATIONAL:
                    raise UserError(
                        self.env._("%(field)s has no fields inside.", field=name)
                    )
                # The next model is also seen through the restrictions.
                current = self._orm_model(info["relation"])

    @api.model
    def _clean_order(self, model, order, scope=None):
        """The order, if it only names fields that can be sorted."""
        if not order:
            return None
        available = self._orm_fields(model, scope=scope)
        clauses = []
        for part in order.split(","):
            words = part.split()
            name = words[0] if words else ""
            direction = words[1].lower() if len(words) > 1 else "asc"
            allowed = name == "id" or (
                name in available and available[name]["sortable"]
            )
            if not allowed or len(words) > 2 or direction not in ("asc", "desc"):
                raise UserError(self.env._("Cannot sort by %s.", part.strip()))
            clauses.append(f"{name} {direction}")
        return ", ".join(clauses)

    @api.model
    def _clean_limit(self, limit, default=DEFAULT_LIMIT, maximum=MAX_LIMIT, scope=None):
        if scope and scope.limit:
            maximum = min(maximum, scope.limit)
            default = min(default, maximum)
        if limit in (None, False):
            return default
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise UserError(self.env._("The limit must be a positive number."))
        return min(limit, maximum)

    @api.model
    def _clean_ids(self, ids, maximum=MAX_BATCH):
        if (
            not isinstance(ids, list)
            or not ids
            or len(ids) > maximum
            or not all(
                isinstance(each, int) and not isinstance(each, bool) for each in ids
            )
        ):
            raise UserError(
                self.env._("ids must be a list of 1 to %s record ids.", maximum)
            )
        return ids

    @api.model
    def _orm_records(self, model, ids, operation="read", scope=None):
        """The records of ``ids``, all of which must exist and be allowed (and match
        the domain of the scope, when there is one)."""
        if scope:
            records = model.search(Domain("id", "in", ids) & scope.domain)
        else:
            records = model.browse(ids).exists()
        missing = set(ids) - set(records.ids)
        if missing:
            raise UserError(
                self.env._("There are no records with the ids %s.", sorted(missing))
            )
        records.check_access(OPERATIONS[operation])
        return records

    # ------------------------------------------------------------------
    # Values
    # ------------------------------------------------------------------

    @api.model
    def _clean_values(self, model, values, scope=None):
        """The values to write, if they are for fields that can be written and have
        the kind of value the field takes."""
        if not isinstance(values, dict) or not values:
            raise UserError(self.env._("values must be an object with the fields."))
        available = self._orm_fields(model, "write", scope)
        result = {}
        for name, value in values.items():
            if name not in available:
                raise UserError(
                    self.env._(
                        "The field %(field)s cannot be written on %(model)s. "
                        "Fields: %(fields)s",
                        field=name,
                        model=model._name,
                        fields=", ".join(sorted(available)),
                    )
                )
            result[name] = self._clean_value(name, available[name], value)
        return result

    def _clean_value(self, name, info, value):
        kind = info["type"]
        wrong = UserError(
            self.env._("The value of %(field)s is not valid.", field=name)
        )
        if value is None or value is False and kind != "boolean":
            if info.get("required"):
                raise wrong
            return False
        if kind == "many2one":
            if not isinstance(value, int) or isinstance(value, bool):
                raise wrong
            return value
        if kind == "many2many":
            if not isinstance(value, list) or not all(
                isinstance(each, int) and not isinstance(each, bool) for each in value
            ):
                raise wrong
            return [Command.set(value)]
        if kind == "selection":
            allowed = [key for key, _label in info.get("selection") or []]
            if value not in allowed:
                raise UserError(
                    self.env._(
                        "%(field)s must be one of: %(values)s",
                        field=name,
                        values=", ".join(map(str, allowed)),
                    )
                )
            return value
        if kind == "boolean":
            if not isinstance(value, bool):
                raise wrong
            return value
        if kind in ("integer", "float", "monetary"):
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise wrong
            return value
        if kind in ("char", "text", "html", "date", "datetime"):
            if not isinstance(value, str):
                raise wrong
            return value
        raise wrong

    @api.model
    @contextmanager
    def _orm_guard(self):
        """Run a change so that what the database refuses (a constraint, a missing
        value it needs) is an error to tell, and the rest is kept as it was."""
        try:
            with self.env.cr.savepoint():
                yield
        except IntegrityError as error:
            reason = getattr(error.diag, "message_primary", None) or str(error)
            raise UserError(
                self.env._("The database refused the values: %s", reason)
            ) from error

    # ------------------------------------------------------------------
    # Answers
    # ------------------------------------------------------------------

    @api.model
    def _orm_read(self, records, names):
        """The records as plain data, with the fields in ``names``."""
        info = records.fields_get(attributes=["type"])
        result = []
        for values in records.read(names):
            result.append(
                {
                    name: self._orm_plain(
                        value, "char" if name == "display_name" else info[name]["type"]
                    )
                    for name, value in values.items()
                }
            )
        return result

    def _orm_plain(self, value, kind):
        """A value of the ORM as something JSON takes."""
        if kind == "many2one":
            return {"id": value[0], "name": value[1]} if value else None
        if kind == "boolean" or kind in ("one2many", "many2many"):
            return value
        if value is False or value is None:
            return None
        if isinstance(value, datetime.datetime | datetime.date):
            return value.isoformat()
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, str):
            text = str(value)
            return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "..."
        return value

    @api.model
    def _orm_named(self, records):
        return [{"id": record.id, "name": record.display_name} for record in records]

    # ------------------------------------------------------------------
    # Operations: what the tools do, with or without the limits of a scope
    # ------------------------------------------------------------------

    @api.model
    def _orm_no_extra(self, kwargs):
        if kwargs:
            raise UserError(
                self.env._("Unknown parameters: %s", ", ".join(sorted(kwargs)))
            )

    @api.model
    def _orm_search_records(
        self,
        scope,
        model_name,
        /,
        domain=None,
        fields=None,
        limit=None,
        offset=None,
        order=None,
        count_only=False,
        group_by=None,
        aggregates=None,
        include_archived=False,
        **kwargs,
    ):
        self._orm_no_extra(kwargs)
        records = self._orm_model(model_name)
        if include_archived:
            records = records.with_context(active_test=False)
        domain = self._clean_domain(records, domain, scope)
        if scope:
            if group_by or aggregates:
                raise UserError(
                    self.env._("This tool lists records: it does not add them up.")
                )
            domain = Domain(domain) & scope.domain
        if count_only:
            return {"count": records.search_count(domain)}
        limit = self._clean_limit(limit, scope=scope)
        if group_by or aggregates:
            return self._orm_aggregate_records(
                None,
                model_name,
                domain=domain,
                group_by=[group_by] if group_by else None,
                measures=aggregates,
                limit=limit,
                include_archived=include_archived,
            )
        if offset is not None and (
            not isinstance(offset, int) or isinstance(offset, bool) or offset < 0
        ):
            raise UserError(self.env._("The offset must be zero or more."))
        names = self._orm_selected_fields(records, fields, scope)
        order = self._clean_order(records, order, scope)
        found = records.search(domain, limit=limit, offset=offset or 0, order=order)
        return {
            "records": self._orm_read(found, names),
            "count": records.search_count(domain),
        }

    @api.model
    def _orm_aggregate_records(
        self,
        scope,
        model_name,
        /,
        domain=None,
        group_by=None,
        measures=None,
        limit=None,
        include_archived=False,
        **kwargs,
    ):
        """How many records there are, and the totals of their numbers, for each
        group: the numbers of a group, never its records."""
        self._orm_no_extra(kwargs)
        records = self._orm_model(model_name)
        if include_archived:
            records = records.with_context(active_test=False)
        domain = self._clean_domain(records, domain, scope)
        if scope:
            domain = Domain(domain) & scope.domain
        dimensions = self._orm_fields(records, scope=scope)
        measurable = self._orm_fields(
            records, scope=scope._replace(fields=scope.measures) if scope else None
        )
        functions = (
            scope.functions if scope and scope.functions else None
        ) or FUNCTIONS
        groupby = self._orm_clean_group_by(dimensions, group_by)
        wanted = self._orm_clean_measures(measurable, functions, measures)
        limit = self._clean_limit(limit, scope=scope)
        rows = records._read_group(
            domain,
            [spec for spec, _info in groupby],
            ["__count"] + wanted,
            limit=limit,
        )
        minimum = scope.min_group if scope else 0
        groups = []
        for row in rows:
            count = row[len(groupby)]
            if count < minimum:
                continue
            groups.append(
                {
                    "group": {
                        spec: self._orm_group_value(value, info)
                        for (spec, info), value in zip(groupby, row, strict=False)
                    },
                    "count": count,
                    "measures": {
                        spec: self._orm_plain(value, "float")
                        for spec, value in zip(
                            wanted, row[len(groupby) + 1 :], strict=True
                        )
                    },
                }
            )
        result = {"groups": groups}
        if minimum:
            result["hidden_groups"] = len(rows) - len(groups)
        return result

    def _orm_clean_group_by(self, dimensions, group_by):
        """The ``(spec, field description)`` of what to group by: fields that can be
        grouped, a date with the size of its periods."""
        if group_by in (None, False):
            return []
        if not isinstance(group_by, list) or len(group_by) > MAX_GROUPS:
            raise UserError(
                self.env._("group_by must be a list of at most %s fields.", MAX_GROUPS)
            )
        result = []
        for spec in group_by:
            name, _sep, granularity = str(spec).partition(":")
            info = dimensions.get(name)
            if not info or not info.get("groupable"):
                raise UserError(self.env._("Cannot group by %s.", name))
            is_date = info["type"] in ("date", "datetime")
            if is_date and granularity not in GRANULARITIES:
                raise UserError(
                    self.env._(
                        "%(field)s is a date: write it as %(field)s:period, with the "
                        "period one of %(periods)s.",
                        field=name,
                        periods=", ".join(GRANULARITIES),
                    )
                )
            if not is_date and granularity:
                raise UserError(self.env._("%s is not a date.", name))
            result.append((spec, info))
        return result

    def _orm_clean_measures(self, measurable, functions, measures):
        """The ``field:function`` to calculate, over numbers that may be added up."""
        if measures in (None, False):
            return []
        if not isinstance(measures, list) or len(measures) > MAX_FIELDS:
            raise UserError(self.env._("measures must be a list of field:function."))
        for spec in measures:
            name, _sep, function = str(spec).partition(":")
            info = measurable.get(name)
            if (
                not info
                or info["type"] not in MEASURE_TYPES
                or not info.get("store")
                or function not in functions
            ):
                raise UserError(
                    self.env._(
                        "%(spec)s cannot be calculated. Fields: %(fields)s. "
                        "Functions: %(functions)s.",
                        spec=spec,
                        fields=", ".join(
                            name
                            for name, info in measurable.items()
                            if info["type"] in MEASURE_TYPES and info.get("store")
                        ),
                        functions=", ".join(sorted(functions)),
                    )
                )
        return list(measures)

    def _orm_group_value(self, value, info):
        if isinstance(value, models.BaseModel):
            return self._orm_named(value)[0] if value else None
        return self._orm_plain(value, info["type"])

    @api.model
    def _orm_read_records(self, scope, model_name, /, ids=None, fields=None, **kwargs):
        self._orm_no_extra(kwargs)
        records = self._orm_model(model_name)
        names = self._orm_selected_fields(records, fields, scope)
        found = self._orm_records(records, self._clean_ids(ids, 100), scope=scope)
        return {"records": self._orm_read(found, names)}

    @api.model
    def _orm_create_records(self, scope, model_name, /, records=None, **kwargs):
        self._orm_no_extra(kwargs)
        target = self._orm_model(model_name, "create")
        if not isinstance(records, list) or not 0 < len(records) <= MAX_BATCH:
            raise UserError(
                self.env._("records must be a list of 1 to %s objects.", MAX_BATCH)
            )
        vals_list = [self._clean_values(target, values, scope) for values in records]
        self._orm_check_required(target, vals_list, scope)
        with self._orm_guard():
            created = target.create(vals_list)
        return {"created": self._orm_named(created)}

    def _orm_check_required(self, target, vals_list, scope=None):
        """What a record needs and does not get from its values or its defaults."""
        required = [
            name
            for name, info in self._orm_fields(target, "write", scope).items()
            if info.get("required")
        ]
        defaults = target.default_get(required)
        for values in vals_list:
            missing = [
                name for name in required if name not in values and name not in defaults
            ]
            if missing:
                raise UserError(
                    self.env._("Missing required fields: %s", ", ".join(missing))
                )

    @api.model
    def _orm_update_records(
        self, scope, model_name, /, ids=None, values=None, **kwargs
    ):
        self._orm_no_extra(kwargs)
        target = self._orm_model(model_name, "write")
        found = self._orm_records(target, self._clean_ids(ids), "write", scope)
        with self._orm_guard():
            found.write(self._clean_values(target, values, scope))
        return {"updated": self._orm_named(found)}

    @api.model
    def _orm_archive_records(self, scope, model_name, /, ids=None, **kwargs):
        self._orm_no_extra(kwargs)
        target = self._orm_model(model_name, "write")
        if "active" not in target._fields:
            raise UserError(self.env._("%s cannot be archived.", model_name))
        found = self._orm_records(
            target.with_context(active_test=False),
            self._clean_ids(ids),
            "write",
            scope,
        )
        found.action_archive()
        return {"archived": self._orm_named(found)}

    @api.model
    def _orm_delete_records(self, scope, model_name, /, ids=None, **kwargs):
        self._orm_no_extra(kwargs)
        target = self._orm_model(model_name, "unlink")
        found = self._orm_records(target, self._clean_ids(ids), "unlink", scope)
        deleted = self._orm_named(found)
        found.unlink()
        return {"deleted": deleted}

    @api.model
    def _orm_is_runnable(self, model, name):
        """Whether ``name`` is a public method of the model that tools may run: not
        one every model has (``write``, ``unlink``...), they have tools of their own."""
        return bool(
            name
            and not name.startswith("_")
            and callable(getattr(model, name, None))
            and not callable(getattr(models.BaseModel, name, None))
        )

    @api.model
    def _orm_method_records(
        self, scope, model_name, /, ids=None, method=None, **kwargs
    ):
        """Press a button of the form on each record, as a person would: if the
        form shows it, and with the rights of the person."""
        self._orm_no_extra(kwargs)
        target = self._orm_model(model_name, "write")
        found = self._orm_records(target, self._clean_ids(ids), "write", scope)
        for record in found:
            self._orm_check_button(record, method, scope)
        opens = []
        with self._orm_guard():
            for record in found:
                action = getattr(record, method)()
                if isinstance(action, dict) and action.get("res_model"):
                    opens.append(action["res_model"])
        result = {"ran": self._orm_named(found)}
        if opens:
            # A window opened for the person: nothing was done until they use it.
            result["opens"] = sorted(set(opens))
        return result

    @api.model
    def _orm_check_button(self, record, method, scope=None):
        """The method is not a button the form hides for this record."""
        form, _model = self._orm_open_form(scope, record._name, record.id, "write")
        buttons = [
            node
            for node in self._orm_form_button_nodes(form)
            if node.get("type") == "object" and node.get("name") == method
        ]
        if buttons and all(self._orm_button_hidden(form, node) for node in buttons):
            raise UserError(
                self.env._(
                    "%(method)s is not available on %(record)s as it stands: the "
                    "screen does not show its button.",
                    method=method,
                    record=record.display_name,
                )
            )

    @api.model
    def _orm_form_button_nodes(self, form):
        """The buttons of the form itself, not those of the views of its lines: they
        are pressed on the lines, and their conditions look at those."""
        return form._view["tree"].xpath(".//button[not(ancestor::field)]")

    @api.model
    def _orm_form_buttons(self, form):
        """``{method: label}`` of the object buttons the screen shows as it stands."""
        buttons = {}
        for node in self._orm_form_button_nodes(form):
            name = node.get("name")
            if (
                node.get("type") == "object"
                and name
                and name not in buttons
                and not self._orm_button_hidden(form, node)
            ):
                buttons[name] = node.get("string") or name
        return buttons

    @api.model
    def _orm_button_hidden(self, form, button):
        """Whether the button, or what holds it, is invisible as the record stands."""
        for node in (button, *button.iterancestors()):
            expression = (node.get("invisible") or "").strip()
            if expression in ("", "0", "False", "false"):
                continue
            if expression in ("1", "True", "true") or safe_eval(
                expression, form._get_eval_context()
            ):
                return True
        return False

    # ------------------------------------------------------------------
    # Forms: records read and filled as the screen does. What it hides or locks
    # as the record stands, what it asks for and what its onchanges fill in.
    # ------------------------------------------------------------------

    @api.model
    def _orm_open_form(self, scope, model_name, record_id, operation):
        """``(form, model)`` of the record, or of a new one when there is no id."""
        if record_id in (None, False):
            model = self._orm_model(model_name, "create")
            record = model.browse()
        else:
            if not isinstance(record_id, int) or isinstance(record_id, bool):
                raise UserError(self.env._("record_id must be the id of a record."))
            model = self._orm_model(model_name, operation)
            record = self._orm_records(model, [record_id], operation, scope)
        try:
            return Form(record), model
        except AssertionError as error:
            raise UserError(
                self.env._(
                    "The form of %(model)s cannot be opened: %(error)s",
                    model=model._name,
                    error=error,
                )
            ) from error

    @api.model
    def _orm_form_fields(self, form, model, scope=None, lines=None):
        """``{name: description}`` of the fields the screen shows, as it stands.
        ``lines`` says what to do with the one2many fields: ``None`` leaves them
        out, ``False`` lists them and ``True`` lists them with their lines."""
        readable = self._orm_fields(model, scope=scope)
        writable = self._orm_fields(model, "write", scope)
        entries = {}
        for name, info in readable.items():
            if (
                name not in form._view["fields"]
                or form._get_modifier(name, "invisible")
                or form._get_modifier(name, "column_invisible")
            ):
                continue
            if info["type"] == "one2many":
                entry = lines is not None and self._orm_form_lines(
                    form, model, name, info, lines
                )
                if entry:
                    entries[name] = entry
                continue
            value = form._values[name]
            if info["type"] == "many2one":
                value = self._orm_related_names(
                    info["relation"], [value] if value else []
                )
                value = value[0] if value else None
            elif info["type"] == "many2many":
                value = self._orm_related_names(info["relation"], list(value))
            else:
                value = self._orm_plain(value, info["type"])
            entry = {
                "name": name,
                "label": info["string"],
                "type": info["type"],
                "value": value,
            }
            if info["type"] == "selection":
                entry["choices"] = [key for key, _label in info.get("selection") or []]
            if info.get("relation"):
                entry["relation"] = info["relation"]
            if form._get_modifier(name, "required"):
                entry["required"] = True
            if name not in writable or form._get_modifier(name, "readonly"):
                entry["locked"] = True
            entries[name] = entry
        return entries

    @api.model
    def _orm_form_lines(self, form, model, name, info, with_lines):
        """The one2many field as the screen has it: whether it can be changed and,
        with ``with_lines``, its lines and the fields they take. ``None`` if the
        tools cannot reach the model of the lines."""
        try:
            line_model = self._orm_model(info["relation"])
        except (UserError, AccessError):
            return None
        restrictions = self.env["ai.tool.orm.restriction"]
        entry = {
            "name": name,
            "label": info["string"],
            "type": "one2many",
            "relation": info["relation"],
        }
        if (
            restrictions._field_level(model._name, name) != "full"
            or restrictions._model_level(info["relation"]) != "full"
            or info.get("readonly")
            or form._get_modifier(name, "readonly")
        ):
            entry["locked"] = True
        if not with_lines:
            return entry
        proxy = form[name]
        rows = []
        for index, line_id in enumerate(proxy.ids):
            shown = self._orm_form_fields(O2MForm(proxy, index), line_model)
            row = {
                "id": line_id if isinstance(line_id, int) else None,
                "values": {key: item["value"] for key, item in shown.items()},
            }
            locked = [key for key, item in shown.items() if item.get("locked")]
            if locked:
                row["locked"] = locked
            rows.append(row)
        entry["lines"] = rows
        if not entry.get("locked"):
            new = self._orm_form_fields(O2MForm(proxy), line_model).values()
            entry["line_fields"] = [
                {key: item[key] for key in item if key != "value"} for item in new
            ]
        return entry

    @api.model
    def _orm_related_names(self, relation, ids):
        """The records as id and name, as ``read`` gives them."""
        return [
            {"id": record.id, "name": record.sudo().display_name}
            for record in self.env[relation].browse(ids).exists()
        ]

    @api.model
    def _orm_form_value(self, name, info, value):
        """The value as the form takes it: records for the relations."""
        clean = self._clean_value(name, info, value)
        if info["type"] == "many2one":
            ids = [clean] if clean else []
        elif info["type"] == "many2many":
            # _clean_value gives [Command.set(ids)]
            ids = clean[0][2] if clean else []
        else:
            return clean
        # The records exist, the person may read them and the tools may reach them.
        return self._orm_records(self._orm_model(info["relation"]), ids)

    @api.model
    def _orm_form_set(self, form, model, values, scope=None, lines=None):
        """Set the values in the order given: the onchange of one can open or
        change another. A one2many field takes the operations on its lines."""
        values = {} if values is None else values
        if not isinstance(values, dict):
            raise UserError(self.env._("values must be an object with the fields."))
        writable = self._orm_fields(model, "write", scope)
        for name, value in values.items():
            # Looked at again for each value: the one before can open or lock it.
            entry = self._orm_form_fields(form, model, scope, lines).get(name)
            if not entry or entry.get("locked"):
                raise UserError(
                    self.env._(
                        "The field %(field)s cannot be set on %(model)s as the screen "
                        "stands: it may be hidden or locked until another field is "
                        "set, so set that one first. Read the form to see which "
                        "fields can be set.",
                        field=name,
                        model=model._name,
                    )
                )
            try:
                if entry["type"] == "one2many":
                    self._orm_form_set_lines(form, name, value)
                else:
                    form[name] = self._orm_form_value(name, writable[name], value)
            except (AssertionError, ValueError) as error:
                raise UserError(
                    self.env._(
                        "The value of %(field)s is not valid: %(error)s",
                        field=name,
                        error=error,
                    )
                ) from error

    @api.model
    def _orm_form_set_lines(self, form, name, operations):
        """Apply to the lines what a person does on the screen: add a line, change
        one by its id or remove it."""
        relation = form._view["fields"][name]["relation"]
        if not isinstance(operations, list):
            raise UserError(
                self.env._("The lines of %s are a list of operations.", name)
            )
        proxy = form[name]
        for operation in operations:
            if not isinstance(operation, dict) or len(operation) != 1:
                raise UserError(
                    self.env._(
                        "Each operation on the lines is an object with ONE key: "
                        '{"add": {values}}, {"edit": {"id": n, "values": {values}}} '
                        'or {"remove": n}.'
                    )
                )
            [(kind, arg)] = operation.items()
            if kind not in LINE_OPERATIONS:
                raise UserError(self.env._("%s is not an operation on lines.", kind))
            line_model = self._orm_model(relation, LINE_OPERATIONS[kind])
            if kind == "add":
                with proxy.new() as line:
                    self._orm_form_set(line, line_model, arg)
                continue
            if kind == "edit" and not isinstance(arg, dict):
                raise UserError(self.env._("edit takes the id and the values."))
            index = self._orm_line_index(
                proxy, arg.get("id") if kind == "edit" else arg
            )
            if kind == "remove":
                proxy.remove(index)
            else:
                with proxy.edit(index) as line:
                    self._orm_form_set(line, line_model, arg.get("values"))

    @api.model
    def _orm_line_index(self, proxy, line_id):
        ids = proxy.ids
        if isinstance(line_id, bool) or line_id not in ids:
            raise UserError(
                self.env._("There is no line with the id %s in the form.", line_id)
            )
        return ids.index(line_id)

    @api.model
    def _orm_form_save(self, form, model, scope=None):
        """Save the form: ``(record, names the tools did not write)``."""
        try:
            changes = form._get_save_values()
        except AssertionError as error:
            raise UserError(
                self.env._("The screen does not accept it: %s", error)
            ) from error
        # A new record's form carries every field, defaults and onchanges included.
        # What the tools may not write is left to the defaults of the model, as
        # create_records leaves it, and told, and so is what the tool does not list.
        restrictions = self.env["ai.tool.orm.restriction"]
        values, dropped = {}, []
        for name, value in changes.items():
            listed = not scope or scope.fields is None or name in scope.fields
            if restrictions._field_level(model._name, name) != "full" or not listed:
                dropped.append(name)
            elif model._fields[name].type == "one2many":
                value = self._orm_form_commands(model._fields[name], value, dropped)
                if value:
                    values[name] = value
            else:
                values[name] = value
        record = form._record
        if values or not record:
            with self._orm_guard():
                [saved] = record.web_save(values, form._view["fields_spec"])
                self.env.flush_all()
            record = model.browse(saved["id"])
        return record, dropped

    @api.model
    def _orm_form_commands(self, field, commands, dropped):
        """The commands on the lines, without the fields the tools may not write: a
        line is left to its defaults, as a record is."""
        restrictions = self.env["ai.tool.orm.restriction"]
        relation = field.comodel_name
        if restrictions._model_level(relation) != "full":
            dropped.append(field.name)
            return []
        line_fields = self.env[relation]._fields
        clean = []
        for command in commands:
            if command[0] in (Command.CREATE, Command.UPDATE):
                values = {
                    key: value
                    for key, value in command[2].items()
                    if restrictions._field_level(relation, key) == "full"
                    and line_fields[key].type != "one2many"
                }
                dropped += [f"{field.name}.{k}" for k in command[2] if k not in values]
                command = (*command[:2], values)
            clean.append(command)
        return clean

    @api.model
    def _orm_form_state(self, form, model, scope):
        """What the screen shows: its fields and, if the tool may press them, the
        buttons it offers."""
        state = {
            "id": form._record.id or None,
            "fields": list(self._orm_form_fields(form, model, scope, True).values()),
        }
        if scope and scope.buttons:
            state["buttons"] = [
                {"name": name, "label": label}
                for name, label in self._orm_form_buttons(form).items()
            ]
        return state

    @api.model
    def _orm_form_read(self, scope, model_name, /, record_id=None, **kwargs):
        self._orm_no_extra(kwargs)
        form, model = self._orm_open_form(scope, model_name, record_id, "read")
        return self._orm_form_state(form, model, scope)

    @api.model
    def _orm_form_fill(
        self, scope, model_name, /, record_id=None, values=None, save=False, **kwargs
    ):
        self._orm_no_extra(kwargs)
        form, model = self._orm_open_form(scope, model_name, record_id, "write")
        self._orm_form_set(form, model, values, scope, False)
        if not save:
            return {"saved": False, **self._orm_form_state(form, model, scope)}
        record, dropped = self._orm_form_save(form, model, scope)
        result = {
            "saved": True,
            "record": {"id": record.id, "name": record.display_name},
        }
        if dropped:
            result["not_written"] = dropped
        return result

    @api.model
    def _orm_screen_fields(self, model):
        """The fields the form view of the model has, ``{name: names}``: for a
        one2many field, those of its lines, taken as the form engine does: from the
        list if it is editable and from the form otherwise."""
        arch = model.get_views([(False, "form")])["views"]["form"]["arch"]
        screen = {}
        for node in etree.fromstring(arch).xpath("//field[not(ancestor::field)]"):
            name = node.get("name")
            screen[name] = set()
            field = model._fields[name]
            if field.type != "one2many":
                continue
            if node.get("invisible") in ("1", "True", "true"):
                continue
            views = {view.tag: view for view in node.xpath("./*[descendant::field]")}
            for view_type in ("list", "form"):
                if view_type not in views:
                    comodel = self.env[field.comodel_name]
                    arch = comodel.get_views([(False, view_type)])["views"][view_type]
                    views[view_type] = etree.fromstring(arch["arch"])
            mode = next(
                (m for m in node.get("mode", "list").split(",") if m != "form"), "list"
            )
            if not (mode == "list" and views["list"].get("editable")):
                mode = "form"
            screen[name] = {f.get("name") for f in views[mode].xpath(".//field")}
        return screen

    @api.model
    def _orm_form_links(self, model, scope=None):
        """``{path: description}`` of the relational fields a form can fill: its
        own and, as ``lines.field``, those of its lines."""
        restrictions = self.env["ai.tool.orm.restriction"]
        screen = self._orm_screen_fields(model)
        links = {
            name: info
            for name, info in self._orm_fields(model, "write", scope).items()
            if info["type"] in ("many2one", "many2many") and name in screen
        }
        for name, info in self._orm_fields(model, scope=scope).items():
            if (
                info["type"] != "one2many"
                or name not in screen
                or info.get("readonly")
                or restrictions._field_level(model._name, name) != "full"
            ):
                continue
            try:
                line_model = self._orm_model(info["relation"], "write")
            except (UserError, AccessError):
                continue
            for sub, sub_info in self._orm_fields(line_model, "write").items():
                if sub_info["type"] in ("many2one", "many2many") and (
                    sub in screen[name]
                ):
                    links[f"{name}.{sub}"] = sub_info
        return links

    @api.model
    def _orm_form_domain(self, form, path):
        """The domain the screen puts on the relational field ``path`` (``line.field``
        for the field of a line), for the form as it stands: that of its view or, if
        it has none, that of the field. ``None`` if it cannot be worked out."""
        name = path
        if "." in path:
            line, name = path.split(".")
            if line not in form._view["fields"]:
                raise UserError(
                    self.env._("The screen does not have the field %s.", line)
                )
            form = O2MForm(form[line])
        if name not in form._view["fields"]:
            raise UserError(self.env._("The screen does not have the field %s.", path))
        info = form._view["fields"][name]
        tree = form._view["tree"]
        level = tree.xpath("count(ancestor::field)")
        nodes = tree.xpath(
            f".//field[@name='{name}'][@domain][count(ancestor::field) = {level}]"
        )
        domain = nodes[0].get("domain") if nodes else info.get("domain")
        if not isinstance(domain, str):
            return domain or []
        try:
            return safe_eval(domain, form._get_eval_context())
        except (NameError, KeyError, ValueError, TypeError, AttributeError):
            return None

    @api.model
    def _orm_form_find(
        self,
        scope,
        model_name,
        /,
        field=None,
        query=None,
        limit=None,
        record_id=None,
        values=None,
        **kwargs,
    ):
        """The records a relational field of the form can take, found by name and
        within the domain the screen gives them for the form as it stands (with the
        ``values`` set first, as ``fill`` does)."""
        self._orm_no_extra(kwargs)
        model = self._orm_model(model_name, "write")
        info = self._orm_form_links(model, scope).get(field)
        if not info:
            raise UserError(
                self.env._(
                    "The form has no field %s to look records for. Give the field "
                    "in the argument field, and the text in query: they are not "
                    "part of values, which are fields of the record to set first.",
                    field,
                )
            )
        if query is not None and not isinstance(query, str):
            raise UserError(self.env._("query must be a text."))
        comodel = self._orm_model(info["relation"])
        form, model = self._orm_open_form(scope, model_name, record_id, "write")
        self._orm_form_set(form, model, values, scope, False)
        domain = self._orm_form_domain(form, field)
        found = comodel.name_search(
            query or "", domain or [], limit=self._clean_limit(limit, scope=scope)
        )
        result = {"records": [{"id": id_, "name": name} for id_, name in found]}
        if domain is None:
            result["filtered"] = False
        return result

    @api.model
    def _orm_form_press(
        self, scope, model_name, /, record_id=None, button=None, **kwargs
    ):
        """Press a button of the form of a record, if the screen shows it."""
        self._orm_no_extra(kwargs)
        if not scope or not scope.buttons:
            raise UserError(self.env._("This tool does not press buttons."))
        if not isinstance(record_id, int) or isinstance(record_id, bool):
            raise UserError(self.env._("record_id must be the id of a record."))
        form, model = self._orm_open_form(scope, model_name, record_id, "write")
        if not self._orm_is_runnable(model, button) or button not in (
            self._orm_form_buttons(form)
        ):
            raise UserError(
                self.env._(
                    "The screen does not show the button %(button)s on this record "
                    "as it stands. Read the form to see its buttons.",
                    button=button,
                )
            )
        return self._orm_method_records(
            scope, model_name, ids=[record_id], method=button
        )

    # ------------------------------------------------------------------
    # Attachments and messages of a form
    # ------------------------------------------------------------------

    def _orm_form_record(self, scope, model_name, record_id, operation="read"):
        """The record of a form tool, if the person and the tool reach it."""
        if not isinstance(record_id, int) or isinstance(record_id, bool):
            raise UserError(self.env._("record_id must be the id of a record."))
        model = self._orm_model(model_name, operation)
        return self._orm_records(model, [record_id], operation, scope)

    @api.model
    def _orm_form_attachments(
        self, scope, model_name, /, record_id=None, attachment_id=None, **kwargs
    ):
        self._orm_no_extra(kwargs)
        if not scope or not scope.attachments:
            raise UserError(self.env._("This tool does not read attachments."))
        record = self._orm_form_record(scope, model_name, record_id)
        domain = [("res_model", "=", record._name), ("res_id", "=", record.id)]
        if attachment_id:
            domain.append(("id", "=", attachment_id))
        result = []
        for attachment in self.env["ir.attachment"].search(domain, limit=scope.limit):
            text = self._orm_attachment_text(attachment)
            result.append(
                {
                    "id": attachment.id,
                    "name": attachment.name,
                    "mimetype": attachment.mimetype,
                    "size": attachment.file_size,
                    "text": text[:MAX_FILE_TEXT],
                    "truncated": len(text) > MAX_FILE_TEXT,
                }
            )
        return {"attachments": result}

    def _orm_attachment_text(self, attachment):
        """Text of the file, as the AI cannot read its binary content. Empty when
        there is none to read, as in images or scanned PDFs."""
        mimetype = attachment.mimetype or ""
        if mimetype == "application/pdf" and extract_text:
            try:
                return extract_text(io.BytesIO(attachment.raw or b"")).strip()
            except Exception:
                # A broken or encrypted file must not hide the other ones.
                _logger.warning("Cannot read attachment %s", attachment.id)
                return ""
        if mimetype.startswith("text/") or mimetype.endswith(("/xml", "+xml")):
            return (attachment.raw or b"").decode(errors="replace")
        return ""

    @api.model
    def _orm_form_messages(
        self, scope, model_name, /, record_id=None, limit=None, offset=0, **kwargs
    ):
        self._orm_no_extra(kwargs)
        if not scope or not scope.messages:
            raise UserError(self.env._("This tool does not handle messages."))
        record = self._orm_form_record(scope, model_name, record_id)
        if not all(
            isinstance(each, int) and each >= 0 for each in (limit or 0, offset or 0)
        ):
            raise UserError(self.env._("limit and offset must be positive numbers."))
        limit = min(limit or scope.limit, scope.limit)
        # Messages without a body only track values, maybe of hidden fields.
        messages = self.env["mail.message"].search(
            [
                ("model", "=", record._name),
                ("res_id", "=", record.id),
                ("message_type", "!=", "user_notification"),
                ("body", "not in", [False, ""]),
            ],
            order="id desc",
            limit=limit + 1,
            offset=offset or 0,
        )
        note = self.env.ref("mail.mt_note")
        result = []
        # The newest ones are taken, and told in the order they were written.
        for message in messages[:limit][::-1]:
            body = html2plaintext(message.body)
            result.append(
                {
                    "id": message.id,
                    "date": message.date.isoformat(),
                    "author": message.author_id.display_name
                    or message.email_from
                    or "",
                    "internal": message.subtype_id == note,
                    "subject": message.subject or "",
                    "body": body[:MAX_TEXT],
                    "truncated": len(body) > MAX_TEXT,
                }
            )
        return {"messages": result, "has_more": len(messages) > limit}

    @api.model
    def _orm_form_templates(self, scope, model_name, /, record_id=None, **kwargs):
        self._orm_no_extra(kwargs)
        if not scope or not scope.messages:
            raise UserError(self.env._("This tool does not handle messages."))
        self._orm_form_record(scope, model_name, record_id)
        templates = self.env["mail.template"].search(
            [("model", "=", model_name)], limit=scope.limit
        )
        return {
            "templates": [
                {
                    "id": template.id,
                    "name": template.name or "",
                    "subject": template.subject or "",
                }
                for template in templates
            ]
        }

    @api.model
    def _orm_form_post(
        self,
        scope,
        model_name,
        /,
        record_id=None,
        message=None,
        template_id=None,
        send=False,
        **kwargs,
    ):
        self._orm_no_extra(kwargs)
        if not scope or not scope.messages:
            raise UserError(self.env._("This tool does not handle messages."))
        if bool(message) == bool(template_id):
            raise UserError(self.env._("Give either message or template_id."))
        record = self._orm_form_record(scope, model_name, record_id, "write")
        if message:
            self.env["ai.tool"]._ai_post_message(message, record=record)
            return {"posted": True}
        template = self.env["mail.template"].search(
            [("id", "=", template_id), ("model", "=", model_name)]
        )
        if not template:
            raise UserError(
                self.env._("There is no template %s for this model.", template_id)
            )
        # Only a true boolean sends: an email cannot be taken back.
        if send is True:
            record.message_post_with_source(
                template, message_type="comment", subtype_xmlid="mail.mt_comment"
            )
            return {"posted": True}
        return {"posted": False, **self._orm_template_preview(template, record)}

    def _orm_template_preview(self, template, record):
        """What sending the template on the record would write, and to whom."""
        values = template._generate_template(
            record.ids,
            ["subject", "body_html", "email_to", "email_cc", "partner_to"],
            recipients_allow_suggested=True,
        )[record.id]
        partners = self.env["res.partner"].browse(values.get("partner_ids") or [])
        return {
            "subject": values.get("subject") or "",
            "body": html2plaintext(values.get("body_html") or "")[:MAX_FILE_TEXT],
            "recipients": partners.mapped("display_name"),
            "email_to": values.get("email_to") or "",
            "email_cc": values.get("email_cc") or "",
        }
