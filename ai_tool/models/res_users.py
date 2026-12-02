# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class ResUsers(models.Model):
    _inherit = "res.users"

    def _get_group_ids(self):
        """The groups of the user, as an AI call sees them.

        The reduction comes after ``super()``: that one is ormcached by user and
        cannot depend on the context, so it keeps holding the groups of the person.
        """
        group_ids = super()._get_group_ids()
        if not self.env.context.get("ai_call"):
            return group_ids
        return self._ai_restrict_group_ids(group_ids)

    def _ai_restrict_group_ids(self, group_ids):
        """Hook: the groups an AI call may use, among those of the person. Return
        a subset of ``group_ids``; never add to them."""
        return self.env["ai.scope"]._reduce_group_ids(group_ids)
