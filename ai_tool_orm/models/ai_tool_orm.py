# Copyright 2026 Dixmit
# Copyright 2026 ForgeFlow
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import datetime
from collections import namedtuple
from contextlib import contextmanager
from decimal import Decimal

from psycopg2 import IntegrityError

from odoo import Command, api, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import mute_logger
from odoo.tools.safe_eval import safe_eval

# Importing the test framework in a running server logs an error: mute it.
with mute_logger("odoo.tests.common"):
    from odoo.tests.form import Form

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
Scope = namedtuple(
    "Scope",
    ["fields", "domain", "limit", "measures", "functions", "min_group"],
    defaults=(None, None, 0),
)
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
    def _orm_method_records(
        self, scope, model_name, /, ids=None, method=None, **kwargs
    ):
        """Press a button of the form on each record, as a person would: if the
        form shows it, and with the rights of the person."""
        self._orm_no_extra(kwargs)
        target = self._orm_model(model_name, "write")
        found = self._orm_records(target, self._clean_ids(ids), "write", scope)
        for record in found:
            self._orm_check_button(record, method)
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
    def _orm_check_button(self, record, method):
        """The method is not a button the form hides for this record."""
        form, _model = self._orm_open_form(record._name, record.id, "write")
        buttons = [
            node
            for node in form._view["tree"].iter("button")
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
    def _orm_open_form(self, model_name, record_id, operation):
        """``(form, model)`` of the record, or of a new one when there is no id."""
        if record_id in (None, False):
            model = self._orm_model(model_name, "create")
            record = model.browse()
        else:
            if not isinstance(record_id, int) or isinstance(record_id, bool):
                raise UserError(self.env._("record_id must be the id of a record."))
            model = self._orm_model(model_name, operation)
            record = self._orm_records(model, [record_id], operation)
        try:
            return Form(record), model
        except AssertionError as error:
            raise UserError(
                self.env._("This screen cannot be opened here: %s", error)
            ) from error

    @api.model
    def _orm_form_fields(self, form, model):
        """``{name: description}`` of the fields the screen shows, as it stands."""
        readable = self._orm_fields(model)
        writable = self._orm_fields(model, "write")
        entries = {}
        for name, info in readable.items():
            if (
                name not in form._view["fields"]
                or info["type"] == "one2many"
                or form._get_modifier(name, "invisible")
            ):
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
    def _orm_form_set(self, form, model, values):
        """Set the values in the order given: the onchange of one can open or
        change another."""
        writable = self._orm_fields(model, "write")
        for name, value in values.items():
            entry = self._orm_form_fields(form, model).get(name)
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
    def _orm_form_save(self, form, model):
        """Save the form: ``(record, names the tools did not write)``."""
        try:
            changes = form._get_save_values()
        except AssertionError as error:
            raise UserError(
                self.env._("The screen does not accept it: %s", error)
            ) from error
        # A new record's form carries every field, defaults and onchanges included.
        # What the tools may not write is left to the defaults of the model, as
        # create_records leaves it, and told. Lines are not written by the tools.
        restrictions = self.env["ai.tool.orm.restriction"]
        values, dropped = {}, []
        for name, value in changes.items():
            if (
                restrictions._field_level(model._name, name) == "full"
                and model._fields[name].type != "one2many"
            ):
                values[name] = value
            else:
                dropped.append(name)
        record = form._record
        if values or not record:
            with self._orm_guard():
                [saved] = record.web_save(values, form._view["fields_spec"])
                self.env.flush_all()
            record = model.browse(saved["id"])
        return record, dropped

    @api.model
    def _orm_read_form(self, model_name, /, record_id=None, **kwargs):
        self._orm_no_extra(kwargs)
        form, model = self._orm_open_form(model_name, record_id, "read")
        entries = self._orm_form_fields(form, model)
        return {
            "id": form._record.id or None,
            "fields": list(entries.values()),
        }

    @api.model
    def _orm_fill_form(
        self, model_name, /, record_id=None, values=None, save=False, **kwargs
    ):
        self._orm_no_extra(kwargs)
        if not isinstance(values or {}, dict):
            raise UserError(self.env._("values must be an object with the fields."))
        form, model = self._orm_open_form(model_name, record_id, "write")
        self._orm_form_set(form, model, values or {})
        entries = self._orm_form_fields(form, model)
        if not save:
            return {
                "saved": False,
                "id": form._record.id or None,
                "fields": list(entries.values()),
            }
        record, dropped = self._orm_form_save(form, model)
        result = {
            "saved": True,
            "record": {"id": record.id, "name": record.display_name},
        }
        if dropped:
            result["not_written"] = dropped
        return result
