# from odoo import models, fields, api, _
# from odoo.exceptions import UserError
#
#
# class FabricSaleOrder(models.Model):
#     _name = "fabric.sale.order"
#     _description = "طلب بيع القماش"
#     _order = "date_order desc"
#
#     name = fields.Char(
#         string=_("رقم الطلب"),
#         required=True,
#         copy=False,
#         readonly=True,
#         default=lambda self: self.env['ir.sequence'].next_by_code('fabric.sale.order') or _('New')
#     )
#
#     client_id = fields.Many2one('client', string=_("العميل"), required=True)
#     date_order = fields.Date(string=_("تاريخ الطلب"), default=fields.Date.context_today)
#
#     state = fields.Selection([
#         ('draft', _('مسودة')),
#         ('confirmed', _('تم التأكيد')),
#         ('delivered', _('تم التسليم')),
#         ('cancelled', _('ملغاة')),
#     ], string=_("الحالة"), default='draft', tracking=True)
#
#     line_ids = fields.One2many('fabric.sale.order.line', 'order_id', string=_("بنود الطلب"))
#
#     # --- Computed Totals ---
#     total_length = fields.Float(string=_("إجمالي الكمية المباعة (متر)"), compute='_compute_totals', store=True)
#     total_rolls = fields.Integer(string=_("إجمالي اللفات"), compute='_compute_totals', store=True)
#     total_subtotal = fields.Float(string=_("الإجمالي الفرعي"), compute='_compute_totals', store=True)
#
#     # --- Financial Fields ---
#     discount_amount = fields.Float(string=_("قيمة الخصم"), default=0.0)
#     shipping_cost = fields.Float(string=_("تكلفة الشحن"), default=0.0)
#     amount_paid = fields.Float(string=_("المبلغ المدفوع"), default=0.0)
#
#     # --- Final Totals ---
#     amount_total = fields.Float(string=_("إجمالي المبلغ الكلي"), compute='_compute_final_totals', store=True)
#     amount_due = fields.Float(string=_("المبلغ المتبقي"), compute='_compute_final_totals', store=True)
#
#     payment_method = fields.Selection([
#         ('cash', 'Cash'),
#         ('bank', 'Bank'),
#         ('instapay', 'Instapay'),
#     ], string="طريقة الدفع", default='cash')
#
#     note = fields.Text(string=_("ملاحظات"))
#
#     # ----------------------
#     # --- Computed Methods
#     # ----------------------
#     @api.depends('line_ids.price_subtotal', 'discount_amount', 'shipping_cost')
#     def _compute_final_totals(self):
#         for rec in self:
#             subtotal = sum(rec.line_ids.mapped('price_subtotal'))
#             rec.amount_total = subtotal - rec.discount_amount + rec.shipping_cost
#             rec.amount_due = rec.amount_total - rec.amount_paid
#
#     @api.depends('line_ids.length', 'line_ids.rolls', 'line_ids.price_subtotal')
#     def _compute_totals(self):
#         for rec in self:
#             rec.total_length = sum(rec.line_ids.mapped('length'))
#             rec.total_rolls = sum(rec.line_ids.mapped('rolls'))
#             rec.total_subtotal = sum(rec.line_ids.mapped('price_subtotal'))
#
#     def action_confirm(self):
#         for order in self:
#             if order.state != 'draft':
#                 continue
#
#             # Compute totals first
#             order._compute_final_totals()
#
#             # Update client balance
#             client = order.client_id
#             client.total_invoiced += order.amount_total
#             client.amount_paid += order.amount_paid
#             client._compute_remaining_balance()  # Update remaining balance
#
#             order.state = 'confirmed'
#
#
# class FabricSaleOrderLine(models.Model):
#     _name = "fabric.sale.order.line"
#     _description = "بنود طلب البيع"
#
#     order_id = fields.Many2one('fabric.sale.order', string=_("الطلب"), ondelete='cascade')
#     shipment_line_id = fields.Many2one('fabric.shipment.line', string=_("البند (Barcode)"), required=True)
#
#     barcode = fields.Char(string=_("الباركود"), related='shipment_line_id.barcode', store=True)
#     fabric_id = fields.Many2one('fabric', string=_("القماش"), related='shipment_line_id.fabric_id', store=True)
#     fabric_detail_id = fields.Many2one('fabric.detail', string=_("تفاصيل اللون"),
#                                        related='shipment_line_id.fabric_detail_id', store=True)
#     length = fields.Float(string=_("الكمية (متر)"), related='shipment_line_id.length', store=True)
#     rolls = fields.Integer(string=_("عدد اللفات"), default=1)
#
#     price_unit = fields.Float(string=_("سعر الوحدة"), default=0.0)
#     price_subtotal = fields.Float(string=_("الإجمالي"), compute='_compute_subtotal', store=True)
#
#     @api.depends('price_unit', 'rolls')
#     def _compute_subtotal(self):
#         for rec in self:
#             rec.price_subtotal = rec.price_unit * rec.rolls
