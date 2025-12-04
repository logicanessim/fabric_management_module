from odoo import models, fields, api, _


class Client(models.Model):
    _name = 'client'
    _description = "العميل"
    _rec_name = "code"

    name = fields.Char(string="الاسم")
    serial_no = fields.Char(string="الرقم التسلسلي", required=True, copy=False, readonly=True,
                            default=lambda self: _('New'))
    description = fields.Text(string="الوصف")
    code = fields.Char(string="الكود", required=True)
    contact_details = fields.Text(string="تفاصيل الاتصال")
    location = fields.Char(string="الموقع")

    total_invoiced = fields.Float(string="إجمالي المبلغ المستحق (الفواتير)", default=0.0, digits=(0, 3))
    amount_paid = fields.Float(string="المبلغ المدفوع", default=0.0, digits=(0, 2))
    remaining_balance = fields.Float(string="المبلغ المتبقي (الرصيد)", compute='_compute_remaining_balance', store=True,
                                     digits=(0, 3))

    @api.depends('total_invoiced', 'amount_paid')
    def _compute_remaining_balance(self):
        for record in self:
            record.remaining_balance = record.total_invoiced - record.amount_paid

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('serial_no', 'New') == 'New':
                vals['serial_no'] = self.env['ir.sequence'].next_by_code('client.serial_no') or _('New')
        return super().create(vals_list)
