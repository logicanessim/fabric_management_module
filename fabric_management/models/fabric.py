from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from odoo.tools import float_round


class Fabric(models.Model):
    _name = 'fabric'
    _description = _("الأقمشة")
    _rec_name = "code"
    _order = "id DESC"

    # ---------------------------------------------------------
    # BASIC FIELDS
    # ---------------------------------------------------------
    code = fields.Char(
        string=_("الكود"),
        index=True,      # Faster search
        required=True
    )

    fabric_name = fields.Char(string=_("اسم القماش"))
    description = fields.Text(string=_("الوصف"))

    # ---------------------------------------------------------
    # MEASUREMENT UNIT
    # ---------------------------------------------------------
    measurement_unit = fields.Selection(
        [
            ('meter', _('متر')),
            ('kg', _('كجم')),
        ],
        string=_("وحدة القياس"),
        required=True,
        default='meter'
    )

    display_measurement = fields.Char(
        string=_("الكمية مع الوحدة"),
        compute="_compute_display_measurement"
    )

    # ---------------------------------------------------------
    # RELATION TO DETAILS
    # ---------------------------------------------------------
    detail_ids = fields.One2many(
        'fabric.detail',
        'fabric_id',
        string=_("الصنف")
    )

    # ---------------------------------------------------------
    # COMPUTED TOTALS
    # ---------------------------------------------------------
    total_rolls = fields.Float(
        string=_("إلتوب"),
        compute="_compute_totals",
        store=True,
        digits=(0, 2)
    )

    total_raw_quantity = fields.Float(
        string=_("إجمالي الخام"),
        compute="_compute_totals",
        store=True,
        digits=(0, 3)
    )

    quantity_colors = fields.Integer(
        string=_("عدد الألوان"),
        compute="_compute_quantity_colors",
        store=True
    )

    # ---------------------------------------------------------
    # SHIPMENT METRICS
    # ---------------------------------------------------------
    shipment_line_ids = fields.One2many(
        'fabric.shipment.line',
        'fabric_id',
        string="بنود الشحنة"
    )

    total_glm = fields.Float(
        string="إجمالي GLM",
        compute="_compute_total_metrics",
        store=True,
        digits=(0, 4),
    )

    total_gsm = fields.Float(
        string="إجمالي GSM",
        compute="_compute_total_metrics",
        store=True,
        digits=(0, 4),
    )

    # ---------------------------------------------------------
    # UNIQUE CONSTRAINTS
    # ---------------------------------------------------------
    _sql_constraints = [
        ('unique_fabric_code', 'unique(code)', '⚠️ الكود يجب أن يكون فريدًا!')
    ]

    # ---------------------------------------------------------
    # COMPUTE FUNCTIONS
    # ---------------------------------------------------------
    @api.depends('detail_ids.rolls_no', 'detail_ids.raw_quantity')
    def _compute_totals(self):
        """Compute total rolls and raw quantity from detail lines."""
        for rec in self:
            rolls = 0
            raw_qty = 0

            for line in rec.detail_ids:
                rolls += line.rolls_no
                raw_qty += line.raw_quantity

            rec.total_rolls = float_round(rolls, precision_digits=2)
            rec.total_raw_quantity = float_round(raw_qty, precision_digits=2)

    @api.depends('detail_ids')
    def _compute_quantity_colors(self):
        """Count number of detail lines (colors)."""
        for rec in self:
            rec.quantity_colors = len(rec.detail_ids.ids)

    @api.depends('total_raw_quantity', 'measurement_unit')
    def _compute_display_measurement(self):
        """Human-readable quantity + unit."""
        for rec in self:
            unit_selection = dict(rec._fields['measurement_unit'].selection)
            unit_label = unit_selection.get(rec.measurement_unit, '')

            if rec.total_raw_quantity:
                rec.display_measurement = f"{rec.total_raw_quantity} {unit_label}"
            else:
                rec.display_measurement = ''

    @api.depends('shipment_line_ids.GLM', 'shipment_line_ids.GSM')
    def _compute_total_metrics(self):
        """Sum GLM and GSM from all related shipment lines."""
        for rec in self:
            glm = 0
            gsm = 0

            for line in rec.shipment_line_ids:
                glm += line.GLM
                gsm += line.GSM

            rec.total_glm = float_round(glm, precision_digits=4)
            rec.total_gsm = float_round(gsm, precision_digits=4)

    # ---------------------------------------------------------
    # ONCHANGE / CONSTRAINS
    # ---------------------------------------------------------
    @api.constrains('code')
    def _check_code(self):
        if self.code and self.code.strip() == "":
            raise ValidationError("⚠️ لا يمكن أن يكون الكود فارغًا أو يحتوي على مسافات فقط.")

    # ---------------------------------------------------------
    # NAME DISPLAY
    # ---------------------------------------------------------
    def name_get(self):
        """Show: CODE - Fabric Name"""
        result = []
        for rec in self:
            parts = list(filter(None, [rec.code, rec.fabric_name]))
            name = " - ".join(parts)
            result.append((rec.id, name))
        return result
