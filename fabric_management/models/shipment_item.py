from odoo import models, fields, _, api
from odoo.exceptions import UserError
from odoo.osv.expression import OR, AND


class FabricShipmentLine(models.Model):
    _name = "fabric.shipment.line"
    _description = "بند شحنة القماش"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = "barcode"

    shipment_id = fields.Many2one('fabric.shipment', string=_("الشحنة"), ondelete='cascade', required=True)

    barcode = fields.Char(string=_("الباركود"), required=True)
    fabric_code_in = fields.Char(string=_("كود القماش (بالملف)"))
    fabric_name_in = fields.Char(string=_("اسم القماش (بالملف)"))
    color_code_in = fields.Char(string=_("كود اللون (بالملف)"))
    color_name_in = fields.Char(string=_("اسم اللون (بالملف)"))

    length = fields.Float(string=_("الطول (متر)"), digits=(0, 3))
    net_weight = fields.Float(string=_("الوزن الصافي "))
    gross_weight = fields.Float(string=_("الوزن الإجمالي"))
    roll_no = fields.Char(string=_("رقم اللفة"))
    width = fields.Float(string=_("العرض"))

    fabric_id = fields.Many2one(
        'fabric',
        string=_("الصنف"),
        help=_("تم ربطه بناءً على البيانات الواردة في الملف."),
        readonly=True,
    )
    fabric_detail_id = fields.Many2one(
        'fabric.detail',
        string=_("تفاصيل اللون"),
        help=_("تم ربطه بناءً على بيانات القماش واللون."),
        readonly=True,
    )
    warehouse_id = fields.Many2one('fabric.warehouse', string=_("المخزن"))

    state = fields.Selection([
        ('draft', _('مسودة')),
        ('validated', _('تم التحقق')),
        ('received', _('مستلمة (في المخزون)')),
        ('sold', _('مباعة')),
        ('returned', _('مرتجعة')),
        ('error', _('خطأ')),
    ], default='draft', string=_("الحالة"), tracking=True)

    error_message = fields.Text(string=_("رسالة الخطأ"), readonly=True)
    scan_date = fields.Datetime(string=_("تاريخ المسح"))
    scan_user_id = fields.Many2one('res.users', string=_("المستخدم الذي قام بالمسح"))
    stock_updated = fields.Boolean(string=_("تم التحديث في المخزون"), default=False, readonly=True)

    _sql_constraints = [
        ('unique_barcode', 'unique(barcode)', '⚠️ الباركود يجب أن يكون فريدًا ولا يمكن تكراره في النظام!'),
    ]

    # New fields for linking to sales
    sale_order_id = fields.Many2one('fabric.sale.order', string=_("طلب البيع"), readonly=True)
    sale_roll_selection_id = fields.Many2one('fabric.sale.roll.selection', string=_("بند لفة المبيعات"), readonly=True)

    GLM = fields.Float(string=_("GLM"), compute="_compute_glm", store=True, digits=(0, 4))
    GLM_gross = fields.Float(string=_("GLM_GW"), compute="_compute_glm", store=True, digits=(0, 4))

    @api.depends('net_weight', 'gross_weight', 'length')
    def _compute_glm(self):
        for rec in self:
            if rec.net_weight and rec.length:
                rec.GLM = rec.net_weight / rec.length
            else:
                rec.GLM = 0.0

            if rec.gross_weight and rec.length:
                rec.GLM_gross = rec.gross_weight / rec.length
            else:
                rec.GLM_gross = 0.0

    # --- GSM Field and Compute ---
    GSM = fields.Float(string=_("GSM"), compute="_compute_gsm", store=True, digits=(0, 4))
    GSM_gross = fields.Float(string=_("GSM_GW"), compute="_compute_gsm", store=True, digits=(0, 4))

    @api.depends('GLM', 'GLM_gross', 'width')
    def _compute_gsm(self):
        for rec in self:
            if rec.GLM > 0 and rec.width > 0:
                rec.GSM = rec.GLM / rec.width
            else:
                rec.GSM = 0.0

            if rec.GLM_gross > 0 and rec.width > 0:
                rec.GSM_gross = rec.GLM_gross / rec.width
            else:
                rec.GSM_gross = 0.0

    is_available = fields.Boolean(
        string="Available for Sale",
        compute="_compute_is_available",
        store=True
    )

    @api.depends('state')
    def _compute_is_available(self):
        for rec in self:
            rec.is_available = rec.state == 'received'

    @api.model
    def create(self, vals):
        return super().create(vals)

    def write(self, vals):
        return super().write(vals)

    def action_validate_line(self):
        """Validate and link the shipment line with master data."""
        for rec in self:
            # rec.ensure_one()
            rec.fabric_id = False
            rec.fabric_detail_id = False
            rec.error_message = False

            # 💡 Check required shipment data
            if not rec.length or rec.length <= 0:
                raise UserError(_("الطول (Length) يجب أن يكون قيمة موجبة."))
            if not rec.roll_no:
                raise UserError(_("رقم اللفة (Roll No) مطلوب."))

            # 🔹 Build Fabric domain
            fabric_domains = []
            if rec.fabric_code_in:
                fabric_domains.append([('code', '=', rec.fabric_code_in)])
            if rec.fabric_name_in:
                fabric_domains.append([('fabric_name', 'ilike', rec.fabric_name_in)])

            if not fabric_domains:
                raise UserError(_("لم يتم توفير بيانات كافية لتحديد القماش."))

            if len(fabric_domains) > 1:
                fabric_domain = OR(fabric_domains)
            else:
                fabric_domain = fabric_domains[0]

            fabric = self.env['fabric'].search(fabric_domain, limit=1)
            if not fabric:
                raise UserError(
                    _("⚠️ القماش '%s' غير مسجل. يرجى تسجيل القماش أولاً.")
                    % (rec.fabric_code_in or rec.fabric_name_in or '-')
                )
            rec.fabric_id = fabric.id

            # 🔹 Build Color domain
            color_domains = []
            if rec.color_code_in:
                color_domains.append([('color_code', '=', rec.color_code_in)])
            if rec.color_name_in:
                color_domains.append([('color_name', 'ilike', rec.color_name_in)])

            if not color_domains:
                raise UserError(_("لم يتم توفير بيانات كافية لتحديد اللون."))

            if len(color_domains) > 1:
                color_domain = OR(color_domains)
            else:
                color_domain = color_domains[0]

            # 🔹 Combine with fabric filter
            final_color_domain = AND([[('fabric_id', '=', fabric.id)], color_domain if color_domain else []])
            fabric_detail = self.env['fabric.detail'].search(final_color_domain, limit=1)

            if not fabric_detail:
                raise UserError(
                    _("⚠️ اللون '%s' غير مربوط بالقماش '%s'.")
                    % (rec.color_code_in or rec.color_name_in or '-', fabric.fabric_name or fabric.code)
                )
            rec.fabric_detail_id = fabric_detail.id
            rec.state = 'validated'

        return True

    def mark_received(self, warehouse_id=False, scanned_by=False):
        """Mark the line as received and assign it to a warehouse."""
        warehouse = None
        if warehouse_id:
            warehouse = self.env['fabric.warehouse'].browse(warehouse_id)
            if warehouse and not warehouse.exists():
                raise UserError(_("⚠️ المخزن المحدد غير موجود."))

        for rec in self:
            if rec.state not in ('validated', 'received'):
                raise UserError(_("لا يمكن استلام بند لم يتم التحقق منه أولاً."))

            if warehouse:
                rec.warehouse_id = warehouse.id
            if not rec.warehouse_id:
                raise UserError(_("يرجى تحديد المخزن قبل تأكيد الاستلام."))

            rec.state = 'received'
            rec.scan_date = fields.Datetime.now()
            rec.scan_user_id = scanned_by or self.env.user
        return True

    def action_validate_all_lines(self):
        """
        Validate ALL lines inside the shipment.
        If any errors exist -> show popup listing all errors.
        """

        error_messages = []  # Entries to show in popup

        # Loop ALL shipment lines
        for rec in self:
            try:
                # Reset before validating
                rec.fabric_id = False
                rec.fabric_detail_id = False
                rec.error_message = False
                rec.state = 'draft'

                # ---------------------------
                #        VALIDATION
                # ---------------------------

                if not rec.length or rec.length <= 0:
                    raise UserError(_("الطول يجب أن يكون قيمة موجبة."))

                if not rec.roll_no:
                    raise UserError(_("رقم اللفة مطلوب."))

                # --- FABRIC DOMAIN ---
                fabric_domains = []
                if rec.fabric_code_in:
                    fabric_domains.append([('code', '=', rec.fabric_code_in)])
                if rec.fabric_name_in:
                    fabric_domains.append([('fabric_name', 'ilike', rec.fabric_name_in)])

                if not fabric_domains:
                    raise UserError(_("لم يتم توفير بيانات كافية لتحديد القماش."))

                fabric_domain = OR(fabric_domains) if len(fabric_domains) > 1 else fabric_domains[0]
                fabric = self.env['fabric'].search(fabric_domain, limit=1)

                if not fabric:
                    raise UserError(_("القماش '%s' غير مسجل.")
                                    % (rec.fabric_code_in or rec.fabric_name_in or "-"))

                rec.fabric_id = fabric.id

                # --- COLOR DOMAIN ---
                color_domains = []
                if rec.color_code_in:
                    color_domains.append([('color_code', '=', rec.color_code_in)])
                if rec.color_name_in:
                    color_domains.append([('color_name', 'ilike', rec.color_name_in)])

                if not color_domains:
                    raise UserError(_("لم يتم توفير بيانات كافية لتحديد اللون."))

                color_domain = OR(color_domains) if len(color_domains) > 1 else color_domains[0]

                final_color_domain = AND([[('fabric_id', '=', fabric.id)], color_domain])
                fabric_detail = self.env['fabric.detail'].search(final_color_domain, limit=1)

                if not fabric_detail:
                    raise UserError(_("اللون '%s' غير مرتبط بالقماش '%s'.")
                                    % (rec.color_code_in or rec.color_name_in or "-",
                                       fabric.fabric_name or fabric.code))

                rec.fabric_detail_id = fabric_detail.id
                rec.state = "validated"

            except Exception as e:

                # Mark line in error mode
                rec.state = 'error'
                rec.error_message = e.args[0] if e.args else str(e)

                # Add to popup list
                error_messages.append(
                    _("السطر (ID %s): %s") % (rec.id, rec.error_message)
                )

        # ---------------------------
        #    SHOW POPUP IF ERRORS
        # ---------------------------
        if error_messages:
            popup_text = "<br/>".join(error_messages)
            raise UserError(_("❌ يوجد أخطاء في بعض السطور:<br/><br/>%s") % popup_text)

        return True
