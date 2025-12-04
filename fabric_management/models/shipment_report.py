from odoo import models, fields, _, api


class FabricShipmentReport(models.AbstractModel):
    """
    Abstract model used for generating computed reporting tables on the shipment form.
    It provides structure for grouped data (by fabric, by color, by warehouse).
    These records are not stored in the database.
    """
    _name = 'fabric.shipment.report'
    _description = _('Shipment Line Reporting Structure')

    # Common fields for most reports
    fabric_id = fields.Many2one('fabric', string=_("القماش"))
    fabric_detail_id = fields.Many2one('fabric.detail', string=_("اللون"))
    warehouse_id = fields.Many2one('fabric.warehouse', string=_("المخزن"))

    # Aggregated quantities
    rolls_count = fields.Integer(string=_("عدد اللفات"))
    raw_quantity = fields.Float(string=_("الكمية الخام"))
    measurement_unit = fields.Selection(
        related='fabric_id.measurement_unit',
        string=_("وحدة القياس"),
        readonly=True,
    )
    display_raw_quantity = fields.Char(
        string=_("الكمية مع الوحدة"),
        compute="_compute_display_raw_quantity",
        store=False,
    )

    # Specific fields for non-received items
    barcode = fields.Char(string=_("الباركود"))
    state = fields.Selection(
        [
            ('draft', _('مسودة')),
            ('imported', _('تم الاستيراد')),
            ('validated', _('تم التحقق')),
        ],
        string=_("الحالة في الشحنة"),
    )

    @api.depends('raw_quantity', 'measurement_unit')
    def _compute_display_raw_quantity(self):
        """Show quantity with its unit."""
        for rec in self:
            unit_label = dict(
                self.env['fabric'].fields_get(allfields=['measurement_unit'])['measurement_unit']['selection']
            ).get(rec.measurement_unit, '')
            rec.display_raw_quantity = f"{rec.raw_quantity or 0:.2f} {unit_label}"