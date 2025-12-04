from odoo import models, fields, _, api


class FabricDetail(models.Model):
    _name = 'fabric.detail'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = _("تفاصيل القماش")
    _rec_name = "color_code_name"
    _order = "id DESC"

    color_code = fields.Char(string=_("رقم اللون"), required=True)
    color_code_name = fields.Char(string=_("كود اللون"), required=True)
    color_name = fields.Char(string=_("اسم اللون"), required=True)

    fabric_id = fields.Many2one('fabric', string=_("القماش"), ondelete='cascade')

    rolls_no = fields.Float(string=_("إلتوب"), default=0.0, digits=(0, 2))
    raw_quantity = fields.Float(string=_("الكمية الخام (متر)"), default=0.0, digits=(0, 4))

    min_quantity = fields.Integer(string=_("حد لعدد الشراء"))

    measurement_unit = fields.Selection(
        [
            ('meter', _('متر')),
            ('kg', _('كجم')),
        ],
        string=_("وحدة القياس"),
        required=True,
        # default='meter',  <-- REMOVE THIS
        compute='_compute_measurement_unit',  # Add compute
        store=True,  # Important for correct data storage
        readonly=False,  # Keep editable in case of unique exceptions
    )

    display_raw_quantity = fields.Char(
        string=_("الكمية مع الوحدة"),
        compute="_compute_display_raw_quantity",
        store=False,
    )

    # 🔹 Prices for each category
    price = fields.Float(string=_("سعر"), digits=(0, 2))
    # price_b = fields.Float(string=_("سعر الفئة B"))
    # price_c = fields.Float(string=_("سعر الفئة C"))

    fabric_code = fields.Char(
        related='fabric_id.code',
        string=_("كود القماش"),
        store=False
    )
    warehouse_stock_ids = fields.One2many(
        'fabric.warehouse.stock',  # The target model
        'fabric_detail_id',  # The field on the target model that links back here
        string=_("المخزون حسب المخازن"),
    )

    @api.depends('raw_quantity', 'measurement_unit')
    def _compute_display_raw_quantity(self):
        """Show quantity with its unit."""
        for rec in self:
            unit_label = dict(
                self.fields_get(allfields=['measurement_unit'])['measurement_unit']['selection']
            ).get(rec.measurement_unit, '')
            rec.display_raw_quantity = f"{rec.raw_quantity or 0} {unit_label}" if rec.raw_quantity else ''

    @api.depends('fabric_id.measurement_unit')
    def _compute_measurement_unit(self):
        for rec in self:
            parent_unit = rec.fabric_id.measurement_unit
            if parent_unit and rec.measurement_unit != parent_unit:
                rec.measurement_unit = parent_unit
            elif not rec.fabric_id and not rec.measurement_unit:
                rec.measurement_unit = 'meter'

    # The fields remain the same
    total_glm = fields.Float(
        string="إجمالي GLM (تفاصيل اللون، لكل البنود)",
        compute="_compute_total_metrics",
        store=True,
        digits=(0, 4),
    )
    total_gsm = fields.Float(
        string="إجمالي GSM (تفاصيل اللون، لكل البنود)",
        compute="_compute_total_metrics",
        store=True,
        digits=(0, 4),
    )

    @api.depends('shipment_line_ids.GLM', 'shipment_line_ids.GSM')
    def _compute_total_metrics(self):
        """Compute the total GLM and GSM from ALL related shipment lines."""
        for rec in self:
            # 💡 Changed: Removed the filter on 'state'
            all_lines = rec.shipment_line_ids

            # Sum GLM and GSM from ALL lines
            rec.total_glm = sum(line.GLM for line in all_lines)
            rec.total_gsm = sum(line.GSM for line in all_lines)

    shipment_line_ids = fields.One2many(
        'fabric.shipment.line',
        'fabric_detail_id',
        string="بنود الشحنة باللون"
    )

    def check_min_stock_alert(self):
        """Checks if rolls_no is below min_quantity and sends a chatter notification."""

        low_stock_records = self.search([
            ('rolls_no', '<', fields.first('min_quantity')),
            ('min_quantity', '>', 0)
        ])

        for record in low_stock_records:
            subject = _("🚨 تنبيه: انخفاض المخزون للقماش '%s'") % record.fabric_id.code
            body = _("""
                **تنبيه انخفاض المخزون**
                <br/>
                تم الوصول إلى الحد الأدنى للمخزون لهذا اللون.
                <br/>
                **كود اللون:** %s
                <br/>
                **كود القماش:** %s
                <br/>
                **الحد الأدنى للرولات:** %s
                <br/>
                **عدد الرولات الحالي:** %s
            """) % (record.color_code, record.fabric_code, record.min_quantity, record.rolls_no)

            # 💡 This method posts the message to the Chatter AND sends a notification
            # to all followers (and potentially other recipients) to their Inbox.
            record.message_post(
                body=body,
                subject=subject,
                # Setting 'message_type' to 'notification' sends it to the user's Inbox
                message_type='notification',
                # Setting 'subtype_xmlid' to 'mail.mt_note' ensures it appears
                # as an internal note/notification in the Chatter itself.
                subtype_xmlid='mail.mt_note'
            )

        return True

    _sql_constraints = [
        ('unique_color_per_fabric', 'unique(color_code, fabric_id)', _("هذا اللون موجود بالفعل لهذا القماش."))
    ]
