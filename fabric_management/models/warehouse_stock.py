from odoo import models, fields, _, api
from odoo.exceptions import ValidationError


class FabricWarehouseStock(models.Model):
    _name = 'fabric.warehouse.stock'
    _description = _("أرصدة المخازن للأقمشة")
    _order = 'warehouse_id, fabric_id, fabric_detail_id'

    warehouse_id = fields.Many2one(
        'fabric.warehouse',
        string=_("المخزن"),
        required=True,
        ondelete='cascade',
    )
    fabric_id = fields.Many2one(
        'fabric',
        string=_("القماش"),
        required=True,
        ondelete='cascade',
    )
    fabric_detail_id = fields.Many2one(
        'fabric.detail',
        string=_("تفاصيل اللون"),
        required=True,
        ondelete='cascade',
    )

    color_code = fields.Char(related='fabric_detail_id.color_code', store=True, string=_("كود اللون"))
    color_name = fields.Char(related='fabric_detail_id.color_name', store=True, string=_("اسم اللون"))
    measurement_unit = fields.Selection(
        related='fabric_detail_id.measurement_unit',
        store=True,
        string=_("وحدة القياس"),
    )

    # ⚠️ FIXED: Changed 'total_rolls' to 'rolls_no'
    rolls_no = fields.Float(string=_("إجمالي اللفات"), default=0.0, digits=(0, 2))
    raw_quantity = fields.Float(string=_("إجمالي الخام"), default=0.0, digits=(0, 3))

    _sql_constraints = [
        (
            'unique_warehouse_fabric_detail',
            'unique(warehouse_id, fabric_detail_id)',
            _('⚠️ لا يمكن تكرار نفس اللون داخل المخزن.'),
        ),
    ]

    # ⚠️ FIXED: Changed 'total_rolls' to 'rolls_no' in the constraint check
    @api.constrains('rolls_no', 'raw_quantity')
    def _check_totals(self):
        for rec in self:
            if rec.rolls_no < 0:
                raise ValidationError(_('إجمالي اللفات لا يمكن أن يكون سالبًا.'))
            if rec.raw_quantity < 0:
                raise ValidationError(_('إجمالي الخام لا يمكن أن يكون سالبًا.'))

