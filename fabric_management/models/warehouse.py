from odoo import models, fields, _, api
from odoo.exceptions import ValidationError


class FabricWarehouse(models.Model):
    _name = 'fabric.warehouse'
    _description = _("مخزن الأقمشة")
    _order = 'name'

    name = fields.Char(string=_("اسم المخزن"), required=True)
    code = fields.Char(string=_("كود المخزن"), required=True, index=True)
    location = fields.Char(string=_("الموقع"))
    active = fields.Boolean(default=True)
    note = fields.Text(string=_("ملاحظات"))

    stock_ids = fields.One2many(
        'fabric.warehouse.stock',
        'warehouse_id',
        string=_("الأرصدة"),
    )

    total_rolls = fields.Float(
        string=_("إجمالي اللفات"),
        compute='_compute_totals',
        store=True,
        digits=(0, 2)
    )
    total_raw_quantity = fields.Float(
        string=_("إجمالي الخام"),
        compute='_compute_totals',
        store=True,
        digits=(0, 3)
    )

    _sql_constraints = [
        ('unique_fabric_warehouse_code', 'unique(code)', _('⚠️ كود المخزن يجب أن يكون فريدًا!')),
    ]

    # ⚠️ FIXED: Changed dependency from 'total_rolls' to 'rolls_no'
    @api.depends('stock_ids.rolls_no', 'stock_ids.raw_quantity')
    def _compute_totals(self):
        for rec in self:
            # ⚠️ FIXED: Changed mapped field from 'total_rolls' to 'rolls_no'
            rec.total_rolls = sum(rec.stock_ids.mapped('rolls_no'))
            rec.total_raw_quantity = sum(rec.stock_ids.mapped('raw_quantity'))

    @api.constrains('total_rolls', 'total_raw_quantity')
    def _check_totals_are_positive(self):
        for rec in self:
            if rec.total_rolls < 0:
                raise ValidationError(_('إجمالي اللفات لا يمكن أن يكون قيمة سالبة.'))
            if rec.total_raw_quantity < 0:
                raise ValidationError(_('إجمالي الخام لا يمكن أن يكون قيمة سالبة.'))


