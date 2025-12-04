# from odoo import models, fields, _, api
# from odoo.exceptions import UserError
#
#
# # --------------------------------------------------------------------------------
# # 2. Roll Selection Line (Barcode Scanning, Pricing & Calculation)
# # --------------------------------------------------------------------------------
# class FabricSaleRollSelection(models.Model):
#     _name = 'fabric.sale.roll.selection'
#     _description = _("اختيار اللفات لطلب المبيعات")
#
#     order_id = fields.Many2one('fabric.sale.order', string=_("طلب المبيعات"), required=True, ondelete='cascade')
#
#     # --- Roll Data Fields ---
#     barcode = fields.Char(string=_("الباركود"), required=True)
#
#     # 💡 FIX: Removed readonly=True to ensure ORM properly saves and reloads the data
#     # and prevents data loss after saving. Read-only should be enforced in XML view.
#     roll_no = fields.Char(string=_("رقم اللفة"), )
#     length = fields.Float(string=_("الطول (متر)"), digits=(0, 3))
#     warehouse_id = fields.Many2one('fabric.warehouse', string=_("المخزن"))
#
#     # 💡 FIX: Removed readonly=True and added required=True to ensure validity
#     fabric_detail_id = fields.Many2one('fabric.detail', string=_("تفاصيل القماش/اللون"), required=True)
#
#     # Related fields to display codes easily as requested by the user
#     fabric_code = fields.Char(related='fabric_detail_id.fabric_id.code', store=True, string=_("كود القماش"))
#     color_code = fields.Char(related='fabric_detail_id.color_code', store=True, string=_("كود اللون"))
#
#     # --- Pricing Fields ---
#     # Automatically populated from price, but editable
#     price_per_meter = fields.Float(string=_("سعر المتر المطبق"), default=0.0)  # Editable Price
#
#     subtotal_cost = fields.Float(string=_("إجمالي سعر اللفة"), compute='_compute_subtotal', store=True)
#
#     # State for return logic
#     state = fields.Selection([
#         ('draft', _('مسودة')),
#         ('confirmed', _('تم التأكيد')),
#         ('returned', _('تم الإرجاع')),
#     ], string=_("الحالة"), default='draft')
#
#     @api.depends('price_per_meter', 'length')
#     def _compute_subtotal(self):
#         """Calculates total price by price * length of the roll."""
#         for rec in self:
#             rec.subtotal_cost = rec.price_per_meter * rec.length
#
#     @api.model
#     def create(self, vals):
#         if 'barcode' in vals:
#             # 1️⃣ Check duplicate in current order
#             order_id = vals.get('order_id')
#             if order_id:
#                 existing = self.env['fabric.sale.roll.selection'].search([
#                     ('order_id', '=', order_id),
#                     ('barcode', '=', vals['barcode'])
#                 ])
#                 if existing:
#                     raise UserError(_("تمت إضافة هذه اللفة بالفعل إلى هذا الطلب."))
#
#             # 2️⃣ Check stock
#             roll = self.env['fabric.shipment.line'].search([
#                 ('barcode', '=', vals['barcode']),
#                 ('state', '=', 'received')
#             ], limit=1)
#             if not roll:
#                 raise UserError(_("الباركود غير موجود، أو تم بيعه بالفعل، أو لم يتم استلامه."))
#
#             # 3️⃣ Auto-fill fields
#             vals['roll_no'] = roll.roll_no
#             vals['length'] = roll.length
#             vals['warehouse_id'] = roll.warehouse_id.id
#             vals['fabric_detail_id'] = roll.fabric_detail_id.id
#             if not vals.get('price_per_meter'):
#                 vals['price_per_meter'] = roll.fabric_detail_id.price
#
#         return super().create(vals)
#
#     def write(self, vals):
#         if 'barcode' in vals:
#             # Repeat same logic for write if barcode changes
#             self.ensure_one()
#             # 1️⃣ Check duplicate
#             duplicate = self.order_id.line_ids.filtered(lambda l: l.barcode == vals['barcode'] and l != self)
#             if duplicate:
#                 raise UserError(_("تمت إضافة هذه اللفة بالفعل إلى هذا الطلب."))
#
#             # 2️⃣ Check stock
#             roll = self.env['fabric.shipment.line'].search([
#                 ('barcode', '=', vals['barcode']),
#                 ('state', '=', 'received')
#             ], limit=1)
#             if not roll:
#                 raise UserError(_("الباركود غير موجود، أو تم بيعه بالفعل، أو لم يتم استلامه."))
#
#             # 3️⃣ Auto-fill
#             vals['roll_no'] = roll.roll_no
#             vals['length'] = roll.length
#             vals['warehouse_id'] = roll.warehouse_id.id
#             vals['fabric_detail_id'] = roll.fabric_detail_id.id
#             if not vals.get('price_per_meter'):
#                 vals['price_per_meter'] = roll.fabric_detail_id.price
#
#         return super().write(vals)
