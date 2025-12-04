from odoo import models, fields, _, api
from odoo.exceptions import UserError


# --------------------------------------------------------------------------------
# 1. Main Sales Order (Header)
# --------------------------------------------------------------------------------
class FabricSaleOrder(models.Model):
    _name = 'fabric.sale.order'
    _description = _("طلب بيع الأقمشة")
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    # --- Standard Fields ---
    name = fields.Char(string=_("رقم الطلب"), required=True, copy=False, readonly=True,
                       default=lambda self: self.env['ir.sequence'].next_by_code('fabric.sale.order') or _('New'))

    client_id = fields.Many2one('client', string=_("العميل"), required=True, tracking=True)

    date_order = fields.Date(string=_("تاريخ الطلب"), default=fields.Date.context_today)
    state = fields.Selection([
        ('draft', _('مسودة')),
        ('confirmed', _('تم التأكيد')),
        ('delivered', _('تم التسليم')),
        ('cancelled', _('ملغاة')),
    ], string=_("الحالة"), default='draft', tracking=True)

    line_ids = fields.One2many('fabric.sale.roll.selection', 'order_id', string=_("بنود الطلب (اللفات)"))

    # --- Computed Totals ---
    @api.depends('line_ids.length', 'line_ids.subtotal_cost', 'line_ids.state')
    def _compute_totals(self):
        """Calculates simple totals from lines (Length, Rolls, Subtotal), excluding 'returned' lines."""
        for rec in self:
            # Filter out lines that are marked as returned
            valid_lines = rec.line_ids.filtered(lambda l: l.state != 'returned')

            rec.total_length = sum(valid_lines.mapped('length'))
            rec.total_rolls = len(valid_lines)
            rec.total_subtotal = sum(valid_lines.mapped('subtotal_cost'))

    total_length = fields.Float(string=_("إجمالي الكمية (متر)"),
                                compute='_compute_totals', store=True, digits=(0, 3))
    total_rolls = fields.Integer(string=_("إجمالي اللفات"),
                                 compute='_compute_totals', store=True)
    total_subtotal = fields.Float(string=_("الإجمالي الفرعي"), compute='_compute_totals', store=True, digits=(0, 3))

    # --- Financial Fields ---
    discount_amount = fields.Float(string=_("قيمة الخصم"), default=0.0, digits=(0, 3))
    shipping_cost = fields.Float(string=_("تكلفة الشحن"), default=0.0, digits=(0, 3))
    amount_paid = fields.Float(string=_("المبلغ المدفوع"), default=0.0, digits=(0, 3))
    payment_method_id = fields.Many2one('fabric.payment.method', string=_("طريقة الدفع"), required=True)

    # --- Final Totals ---
    amount_total = fields.Float(string=_("إجمالي المبلغ الكلي"), compute='_compute_final_totals', store=True,
                                digits=(0, 3))
    amount_due = fields.Float(string=_("المبلغ المتبقي / الزائد"), compute='_compute_final_totals', store=True,
                              digits=(0, 3))

    note = fields.Text(string=_("دفتر الملاحظات"))

    @api.depends('total_subtotal', 'discount_amount', 'shipping_cost', 'amount_paid')
    def _compute_final_totals(self):
        """Calculates final total and remaining due amount."""
        for rec in self:
            # Total = Subtotal - Discount + Shipping
            total = rec.total_subtotal - rec.discount_amount + rec.shipping_cost
            rec.amount_total = total

            # Due = Total - Paid. Negative means overpaid (credit on client account).
            rec.amount_due = total - rec.amount_paid

    def action_confirm(self):
        """
        Confirms the order, updates stock (FabricShipmentLine to 'sold'),
        and updates the client's total_invoiced and amount_paid.
        """
        for order in self:
            # Filter out returned lines before checking if the order is empty
            lines_to_confirm = order.line_ids.filtered(lambda l: l.state != 'returned')

            if not lines_to_confirm:
                raise UserError(_("لا يمكن تأكيد طلب بيع فارغ. يرجى إضافة لفة واحدة على الأقل."))

            # Check for duplicate barcodes *before* confirmation, just in case
            # the user bypassed the onchange (e.g. via copy/paste)
            barcodes = lines_to_confirm.mapped('barcode')
            if len(barcodes) != len(set(barcodes)):
                raise UserError(_("تحتوي بنود الطلب على باركود مكرر. يرجى مراجعة القائمة."))

            # 1. Update Stock
            stock_updates = {}
            for roll_selection in lines_to_confirm:
                roll = self.env['fabric.shipment.line'].search([
                    ('barcode', '=', roll_selection.barcode),
                    ('state', '=', 'received'),  # Only available stock
                ], limit=1)

                if not roll:
                    # This check is crucial in case stock was moved/sold elsewhere just before confirmation
                    raise UserError(
                        _("اللفة بالباركود %s غير متوفرة في المخزون أو تم بيعها بالفعل.") % roll_selection.barcode)

                # Mark roll as sold and link to the sales order
                roll.write({
                    'state': 'sold',
                    'sale_order_id': order.id,
                    'sale_roll_selection_id': roll_selection.id,
                })

                # Update the state of the sales line itself
                roll_selection.write({'state': 'confirmed'})

                detail_id = roll.fabric_detail_id.id
                if detail_id not in stock_updates:
                    stock_updates[detail_id] = {'rolls_no': 0, 'raw_quantity': 0.0, 'warehouse_rolls': {}}

                stock_updates[detail_id]['rolls_no'] += 1
                stock_updates[detail_id]['raw_quantity'] += roll.length

                warehouse_id = roll.warehouse_id.id
                if warehouse_id not in stock_updates[detail_id]['warehouse_rolls']:
                    stock_updates[detail_id]['warehouse_rolls'][warehouse_id] = {'rolls_no': 0, 'raw_quantity': 0.0}

                stock_updates[detail_id]['warehouse_rolls'][warehouse_id]['rolls_no'] += 1
                stock_updates[detail_id]['warehouse_rolls'][warehouse_id]['raw_quantity'] += roll.length

            # Perform the aggregated stock deduction
            for detail_id, data in stock_updates.items():
                detail = self.env['fabric.detail'].browse(detail_id)
                # Note: The raw_quantity and rolls_no should be negative values from the sales order
                # The deduction logic is correct (e.g., detail.rolls_no - 1 roll)
                detail.write({
                    'rolls_no': detail.rolls_no - data['rolls_no'],
                    'raw_quantity': detail.raw_quantity - data['raw_quantity'],
                })

                # Update Warehouse Stock
                for warehouse_id, w_data in data['warehouse_rolls'].items():
                    stock_record = self.env['fabric.warehouse.stock'].search([
                        ('warehouse_id', '=', warehouse_id),
                        ('fabric_detail_id', '=', detail_id),
                    ], limit=1)

                    if stock_record:
                        stock_record.write({
                            'rolls_no': stock_record.rolls_no - w_data['rolls_no'],
                            'raw_quantity': stock_record.raw_quantity - w_data['raw_quantity'],
                        })

            # 2. Update Client's Account (client.py model)
            client = order.client_id
            if client:
                client.write({
                    'total_invoiced': client.total_invoiced + order.amount_total,
                    'amount_paid': client.amount_paid + order.amount_paid,
                })

            # 3. Set State
            order.state = 'confirmed'
        return True

    def action_delivery(self):
        self.write({'state': 'delivered'})

    def action_cancel(self):
        # NOTE: Add logic here to return stock if needed before cancelling
        self.write({'state': 'cancelled'})

    def action_return_roll(self, roll_selection_id):
        """
        Handles the return of a single roll.
        This method should be triggered from the UI (e.g., a smart button or wizard).
        """
        roll_sel = self.env['fabric.sale.roll.selection'].browse(roll_selection_id)
        if not roll_sel:
            raise UserError(_("تم توفير معرف لفة غير صالح."))

        order = roll_sel.order_id
        if order.state not in ('confirmed', 'delivered'):
            raise UserError(_("لا يمكن إرجاع اللفات إلا من الطلبات المؤكدة أو التي تم تسليمها."))

        if roll_sel.state == 'returned':
            raise UserError(_("تم إرجاع هذه اللفة بالفعل."))

        # 1. Revert Stock: Find the sold roll in stock
        sold_roll = self.env['fabric.shipment.line'].search([
            ('sale_roll_selection_id', '=', roll_sel.id),
            ('state', '=', 'sold'),
        ], limit=1)

        if not sold_roll:
            # We assume it should be found and in 'sold' state if the line is 'confirmed'
            raise UserError(_("لم يتم العثور على اللفة في المخزون المباع أو تم إرجاعها بالفعل."))

        # 2. Update Roll State to 'returned' and remove sales link
        sold_roll.write({
            'state': 'returned',
            'sale_order_id': False,
            'sale_roll_selection_id': False,
        })

        # 3. Increase stock (reverse the confirmation stock reduction)
        length = sold_roll.length
        detail = sold_roll.fabric_detail_id
        warehouse = sold_roll.warehouse_id

        # Update Fabric Detail (Template Stock)
        detail.write({
            'rolls_no': detail.rolls_no + 1,
            'raw_quantity': detail.raw_quantity + length,
        })

        # Update Warehouse Stock
        warehouse_stock = self.env['fabric.warehouse.stock'].search([
            ('warehouse_id', '=', warehouse.id),
            ('fabric_detail_id', '=', detail.id),
        ], limit=1)
        if warehouse_stock:
            warehouse_stock.write({
                'rolls_no': warehouse_stock.rolls_no + 1,
                'raw_quantity': warehouse_stock.raw_quantity + length,
            })

        # 4. Mark the sale roll as 'returned' (This triggers _compute_totals on the order)
        roll_sel.write({'state': 'returned'})

        # 5. Adjust Client Balance (Issue Credit/Refund)
        # Note: The refund amount should be calculated based on the returned line's cost
        refund_amount = roll_sel.subtotal_cost

        client = order.client_id
        if client:
            # We decrease the Total Invoiced (since this roll's invoice value is effectively canceled)
            client.write({
                'total_invoiced': client.total_invoiced - refund_amount,
            })

        # Since roll_sel.write({'state': 'returned'}) triggered the totals re-computation
        # (due to the dependency change in _compute_totals), the amount_total/amount_due
        # on the order should now reflect the return.

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('تمت معالجة الإرجاع'),
                'message': _('تم إرجاع اللفة بالباركود %s وتم تعديل رصيد العميل بمبلغ %s.') % (
                    roll_sel.barcode, refund_amount),
                'sticky': False,
            }
        }

    def action_view_stock_moves(self):
        """Action to view the sold shipment lines (rolls) linked to this order."""
        self.ensure_one()
        # Search for all fabric.shipment.line records linked to the current order
        sold_rolls = self.env['fabric.shipment.line'].search([('sale_order_id', '=', self.id)])

        return {
            'name': _('اللفات المباعة'),
            'type': 'ir.actions.act_window',
            'res_model': 'fabric.shipment.line',
            'view_mode': 'tree,form',
            # Filter by the rolls found
            'domain': [('id', 'in', sold_rolls.ids)],
            'context': {'create': False, 'edit': False},
            'target': 'current',
        }


# --------------------------------------------------------------------------------
# 2. Roll Selection Line (Barcode Scanning, Pricing & Calculation)
# --------------------------------------------------------------------------------
# --------------------------------------------------------------------------------
# 2. Roll Selection Line (Barcode Scanning, Pricing & Calculation)
# --------------------------------------------------------------------------------
class FabricSaleRollSelection(models.Model):
    _name = 'fabric.sale.roll.selection'
    _description = _("اختيار اللفات لطلب المبيعات")

    order_id = fields.Many2one('fabric.sale.order', string=_("طلب المبيعات"), required=True, ondelete='cascade')

    # --- Roll Data Fields ---
    barcode = fields.Char(string=_("الباركود"), required=True)

    # 💡 FIX: Removed readonly=True to ensure ORM properly saves and reloads the data
    # and prevents data loss after saving. Read-only should be enforced in XML view.
    roll_no = fields.Char(string=_("رقم اللفة"), )
    length = fields.Float(string=_("الطول (متر)"), digits=(0, 3))
    warehouse_id = fields.Many2one('fabric.warehouse', string=_("المخزن"))

    # 💡 FIX: Removed readonly=True and added required=True to ensure validity
    fabric_detail_id = fields.Many2one('fabric.detail', string=_("تفاصيل القماش/اللون"), required=True)

    # Related fields to display codes easily as requested by the user
    fabric_code = fields.Char(related='fabric_detail_id.fabric_id.code', store=True, string=_("كود القماش"))
    color_code = fields.Char(related='fabric_detail_id.color_code', store=True, string=_("كود اللون"))

    # --- Pricing Fields ---
    # Automatically populated from price, but editable
    price_per_meter = fields.Float(string=_("سعر المتر المطبق"), default=0.0)  # Editable Price

    subtotal_cost = fields.Float(string=_("إجمالي سعر اللفة"), compute='_compute_subtotal', store=True)

    # State for return logic
    state = fields.Selection([
        ('draft', _('مسودة')),
        ('confirmed', _('تم التأكيد')),
        ('returned', _('تم الإرجاع')),
    ], string=_("الحالة"), default='draft')

    @api.depends('price_per_meter', 'length')
    def _compute_subtotal(self):
        """Calculates total price by price * length of the roll."""
        for rec in self:
            rec.subtotal_cost = rec.price_per_meter * rec.length

    @api.onchange('barcode')
    def onchange_barcode(self):
        """Scans/Enters Barcode, fetches roll info and sets default price."""
        if not self.barcode:
            return {}

        # 1. Check for duplicate roll in the current order (including unsaved lines)
        existing_roll_in_order = self.order_id.line_ids.filtered(
            # The condition 'r != self' excludes the current line while checking against all others
            lambda r: r.barcode == self.barcode and r != self
        )

        if existing_roll_in_order:
            self.barcode = False
            return {'warning': {
                'title': _("⚠ لفة مكررة"),
                'message': _("تمت إضافة هذه اللفة بالفعل إلى هذا الطلب."),
            }}

        # 2. Check Stock
        roll = self.env['fabric.shipment.line'].search([
            ('barcode', '=', self.barcode),
            ('state', '=', 'received'),
        ], limit=1)

        if not roll:
            self.barcode = False
            return {'warning': {
                'title': _("⚠ خطأ في الباركود"),
                'message': _("الباركود غير موجود، أو تم بيع هذه اللفة بالفعل، أو لم يتم استلامها بعد."),
            }}

        # 3. Populate Fields (Now they are regular stored fields)
        self.roll_no = roll.roll_no
        self.length = roll.length
        self.warehouse_id = roll.warehouse_id.id
        self.fabric_detail_id = roll.fabric_detail_id.id

        # 4. Set Default Price
        if not self.price_per_meter or self.price_per_meter == 0.0:
            self.price_per_meter = roll.fabric_detail_id.price

        # 5. Return an empty dictionary to ensure the data persists correctly
        return {}