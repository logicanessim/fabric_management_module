from odoo import models, fields, _


class FabricPaymentMethod(models.Model):
    _name = 'fabric.payment.method'
    _description = _("طريقة الدفع")

    name = fields.Char(string=_("طريقة الدفع"), required=True)
    code = fields.Char(string=_("الكود"))
    description = fields.Text(string=_("الوصف"))