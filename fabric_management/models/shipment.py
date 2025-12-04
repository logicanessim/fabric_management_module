import base64
import csv
import io
import logging

from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class FabricShipment(models.Model):
    _name = "fabric.shipment"
    _description = _("شحنة قماش")
    _order = "create_date desc"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name ="shipment_name"

    name = fields.Char(string=_("serial_no"), required=True, copy=False, default="New", readonly=True)
    shipment_name = fields.Char(string=_("رقم الشحنة"))
    manifest_file = fields.Binary(string=_("ملف الشحنة"))
    manifest_filename = fields.Char(string=_("اسم الملف"))
    state = fields.Selection(
        [
            ('draft', _('مسودة')),
            ('imported', _('تم الاستيراد')),
            ('receiving', _('جاري الاستلام')),
            ('received', _('تم الاستلام')),
            ('cancelled', _('ملغاة')),
        ],
        string=_("الحالة"),
        default='draft',
        tracking=True,
    )
    note = fields.Text(string=_("ملاحظات"))

    line_ids = fields.One2many('fabric.shipment.line', 'shipment_id', string=_("بنود الشحنة"))

    total_lines = fields.Integer(string=_("عدد البنود"), compute="_compute_totals", store=True)
    validated_lines = fields.Integer(string=_("بنود مؤكدة"), compute="_compute_totals", store=True)
    received_lines = fields.Integer(string=_("عدد إلتوب مستلمة"), compute="_compute_totals", store=True)
    total_rolls = fields.Integer(string=_("عدد إلتوب"), compute="_compute_totals", store=True)
    total_raw_quantity = fields.Float(string=_("إجمالي الخام (من الملف)"), compute="_compute_totals", store=True,
                                      digits=(0, 3))

    # حقل جديد: بنود لم يتم استلامها بعد (مسودة أو مؤكدة)
    not_received_line_ids = fields.One2many(
        'fabric.shipment.line',
        'shipment_id',
        string=_("بنود لم يتم استلامها"),
        compute='_compute_not_received_lines',
        store=False,  # ليس للتخزين، يتم حسابه ديناميكيًا
    )

    @api.depends('line_ids.state')
    def _compute_not_received_lines(self):
        """تصفية بنود الشحنة التي لم يتم استلامها (ليست 'received')."""
        for shipment in self:
            shipment.not_received_line_ids = shipment.line_ids.filtered(
                # تشمل 'receiving' لأن البنود في هذه الحالة لم تُحدَّث في المخزون بعد
                lambda line: line.state in ('draft', 'validated', 'receiving')
            )
    # the end of this part.

    warehouse_ids = fields.Many2many(
        'fabric.warehouse',
        string=_("المخازن المشاركة"),
        compute='_compute_warehouses',
        store=False,
    )

    receipt_date = fields.Datetime(string=_("تاريخ الاستلام"))

    # Field for Notebook 1: General Fabric Type Summary
    fabric_summary_ids = fields.One2many(
        'fabric.shipment.summary',
        'shipment_id',
        string=_("ملخص حسب نوع القماش"),
        compute='_compute_summaries',
        store=False,
    )

    # Field for Notebook 2: Fabric Detail (Color) Summary
    fabric_detail_summary_ids = fields.One2many(
        'fabric.shipment.detail.summary',
        'shipment_id',
        string=_("ملخص حسب القماش واللون"),
        compute='_compute_summaries',
        store=False,
    )

    # Field for Notebook 4: Warehouse Summary
    warehouse_summary_ids = fields.One2many(
        'fabric.shipment.warehouse.summary',
        'shipment_id',
        string=_("ملخص حسب المخزن"),
        compute='_compute_summaries',
        store=False,
    )

    # ... existing methods ...

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('fabric.shipment') or _('New')
        return super().create(vals)

    @api.depends('line_ids', 'line_ids.state', 'line_ids.length')
    def _compute_totals(self):
        for rec in self:
            rec.total_lines = len(rec.line_ids)
            rec.validated_lines = len(rec.line_ids.filtered(lambda l: l.state in ('validated', 'received')))
            rec.received_lines = len(rec.line_ids.filtered(lambda l: l.state == 'received'))
            rec.total_rolls = float(rec.total_lines)
            rec.total_raw_quantity = sum(rec.line_ids.mapped('length'))

    @api.depends('line_ids.warehouse_id')
    def _compute_warehouses(self):
        for rec in self:
            rec.warehouse_ids = rec.line_ids.mapped('warehouse_id')

    def action_import_manifest(self):
        self.ensure_one()
        if not self.manifest_file:
            raise UserError(_("يرجى تحميل ملف الشحنة أولاً."))

        decoded = base64.b64decode(self.manifest_file)
        stream = self._decode_to_stream(decoded)
        reader = csv.DictReader(stream)

        required_columns = {
            'barcode', 'fabric_code', 'color_code', 'length', 'net_weight', 'gross_weight', 'roll_no', 'width'
        }
        header = set([h.strip().lower() for h in reader.fieldnames or []])
        missing_columns = required_columns - header
        if missing_columns:
            raise UserError(_("الأعمدة التالية مفقودة من الملف: %s") % ', '.join(missing_columns))

        # Remove existing lines before re-importing
        self.line_ids.unlink()

        line_model = self.env['fabric.shipment.line']
        line_number = 1
        for row in reader:
            line_number += 1
            normalized = {key.strip().lower(): (value or '').strip() for key, value in row.items()}

            # Check if all values in the normalized row are empty strings
            if all(not val for val in normalized.values()):
                _logger.info("Skipping empty line number %s in manifest.", line_number)
                continue

            try:
                vals = self._prepare_line_vals_from_row(normalized)
                vals.update({
                    'shipment_id': self.id,
                })
                line = line_model.create(vals)
                line.action_validate_line()
            except UserError as ue:
                msg = ue.args[0] if ue.args else str(ue)
                raise UserError(_("خطأ في السطر %s: %s") % (line_number, msg))

            except Exception as ex:
                _logger.exception("خطأ أثناء استيراد الشحنة: %s", ex)
                raise UserError(_("تعذر معالجة السطر %s بسبب خطأ غير متوقع: %s") % (line_number, str(ex)))

        self.state = 'imported'
        return True

    def _decode_to_stream(self, binary_data):
        """Decode binary data to a text stream suitable for csv reader."""
        encodings = ('utf-8-sig', 'utf-16', 'windows-1256', 'latin-1')
        for encoding in encodings:
            try:
                text = binary_data.decode(encoding)
                return io.StringIO(text)
            except UnicodeDecodeError:
                continue
        raise UserError(_("تعذر قراءة الملف. يرجى التأكد من أن الترميز UTF-8."))

    def _prepare_line_vals_from_row(self, row):
        """Map csv row into shipment line values."""
        def _to_float(value):
            if not value:
                return 0.0
            value = value.replace(',', '.')
            try:
                return float(value)
            except ValueError:
                raise UserError(_("القيمة '%s' غير صالحة كرقم.") % value)

        vals = {
            'barcode': row.get('barcode'),
            # 'fabric_name_in': row.get('fabric_name'),
            'fabric_code_in': row.get('fabric_code'),
            # 'color_name_in': row.get('color_name'),
            'color_code_in': row.get('color_code'),
            'length': _to_float(row.get('length')),
            'net_weight': _to_float(row.get('net_weight')),
            'gross_weight': _to_float(row.get('gross_weight')),
            'roll_no': row.get('roll_no'),
            'width': _to_float(row.get('width')),
        }

        if not vals['barcode']:
            raise UserError(_("الباركود مطلوب لكل بند."))
        return vals

    def action_set_receiving(self):
        for rec in self:
            if rec.state not in ('imported', 'receiving'):
                raise UserError(_("لا يمكن تغيير الحالة إلى 'جاري الاستلام' إلا بعد استيراد الملف."))
            rec.state = 'receiving'
        return True

    # def action_finalize_receipt(self):
    #     for rec in self:
    #         if any(line.state != 'received' for line in rec.line_ids):
    #             raise UserError(_("هناك بنود لم يتم استلامها بعد."))
    #         rec._update_stock_for_lines(rec.line_ids)
    #         rec.state = 'received'
    #         rec.receipt_date = fields.Datetime.now()
    #     return True

    def action_reset_to_draft(self):
        for rec in self:
            rec.state = 'draft'
            rec.line_ids.unlink()
        return True

    def action_register_scan(self, barcode, warehouse_id):
        self.ensure_one()
        if self.state not in ('imported', 'receiving'):
            raise UserError(_("لا يمكن تسجيل عمليات المسح في هذه الحالة."))

        line = self.line_ids.filtered(lambda l: l.barcode == barcode)
        if not line:
            raise UserError(_("الباركود '%s' غير موجود في هذه الشحنة.") % barcode)
        line.ensure_one()
        if line.state == 'draft':
            line.action_validate_line()

        line.mark_received(warehouse_id=warehouse_id, scanned_by=self.env.user)
        self._update_stock_for_lines(line)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('تم'),
                'message': _('تم تسجيل اللفة بنجاح.'),
                'sticky': False,
            }
        }

    def _ensure_line_links(self, line):
        """
        Ensure line has fabric_id and fabric_detail_id before stock update.
        Used when finalizing receipt.
        """
        # Make sure fabric exists
        fabric = line.fabric_id
        if not fabric and line.fabric_code_in:
            fabric = self.env['fabric'].search([('code', '=', line.fabric_code_in)], limit=1)

        if not fabric:
            raise UserError(_("لم يتم العثور على القماش للبند '%s'.") % line.barcode)

        # Make sure fabric_detail exists
        detail = line.fabric_detail_id
        if not detail:
            # Find detail by color code or name
            search_domain = [('fabric_id', '=', fabric.id)]
            if line.color_code_in:
                search_domain.append(('color_code', '=', line.color_code_in))
            elif line.color_name_in:
                search_domain.append(('color_name', 'ilike', line.color_name_in))

            detail = self.env['fabric.detail'].search(search_domain, limit=1)

        if not detail:
            # Create missing fabric detail
            detail = self.env['fabric.detail'].create({
                'fabric_id': fabric.id,
                'color_code': line.color_code_in or False,
                'color_name': line.color_name_in or line.color_code_in,
                'rolls_no': 0.0,
                'raw_quantity': 0.0,
                'measurement_unit': fabric.measurement_unit or 'meter',
            })

        # Assign back
        if not line.fabric_id:
            line.fabric_id = fabric.id
        if not line.fabric_detail_id:
            line.fabric_detail_id = detail.id

        return detail

    def action_finalize_receipt(self):
        """
        Finalize shipment and update warehouse stock + fabric details.
        """
        for rec in self:
            # Make sure all lines are received
            # if any(line.state != 'received' for line in rec.line_ids):
            #     raise UserError(_("يجب استلام جميع البنود أولاً."))

            received_lines = rec.line_ids.filtered(
                lambda l: l.state == 'received' and not l.stock_updated
            )

            for line in received_lines:
                # Warehouse must be set
                if not line.warehouse_id:
                    raise UserError(_("يجب تحديد مخزن للبند '%s'.") % line.barcode)

                # Ensure fabric_id and detail_id exist
                self._ensure_line_links(line)

            # Now perform stock logic
            rec._update_stock_for_lines(received_lines)

            # Check if the entire shipment is complete
            all_received = all(line.state == 'received' for line in rec.line_ids)

            if all_received:
                rec.state = 'received'
                rec.receipt_date = fields.Datetime.now()

        return True

    def _update_stock_for_lines(self, lines):
        """
        Updates the warehouse stock (fabric.warehouse.stock) and the parent
        fabric.detail totals for a set of received shipment lines.
        :param lines: Recordset of fabric.shipment.line records
        """
        stock_model = self.env['fabric.warehouse.stock']
        detail_updates = {}  # {detail_id: {'rolls': roll_count_change, 'raw': raw_qty_change}}

        # Process only received lines that have NOT yet updated stock
        for line in lines.filtered(lambda l: l.state == 'received' and not l.stock_updated):
            detail = line.fabric_detail_id
            warehouse = line.warehouse_id

            # --- 1. Find or create the fabric.warehouse.stock record ---
            stock_record = stock_model.search([
                ('warehouse_id', '=', warehouse.id),
                ('fabric_detail_id', '=', detail.id),
            ], limit=1)

            if not stock_record:
                # Create stock record if it does not exist
                stock_model.create({
                    'warehouse_id': warehouse.id,
                    'fabric_id': detail.fabric_id.id,  # Link to parent fabric
                    'fabric_detail_id': detail.id,
                    'rolls_no': 1.0,  # This is the first roll
                    'raw_quantity': line.length,
                })
            else:
                # Update existing stock record
                stock_record.write({
                    'rolls_no': stock_record.rolls_no + 1.0,
                    'raw_quantity': stock_record.raw_quantity + line.length,
                })

            # --- 2. Accumulate updates for fabric.detail (Parent of all stock) ---
            if detail.id not in detail_updates:
                detail_updates[detail.id] = {'rolls': 0.0, 'raw': 0.0}

            detail_updates[detail.id]['rolls'] += 1.0
            detail_updates[detail.id]['raw'] += line.length

            # --- 3. Mark the line as stock updated ---
            line.stock_updated = True

        # --- 4. Update fabric.detail totals (to trigger fabric totals update) ---
        for detail_id, updates in detail_updates.items():
            detail = self.env['fabric.detail'].browse(detail_id)
            if detail.exists():
                detail.write({
                    'rolls_no': detail.rolls_no + updates['rolls'],
                    'raw_quantity': detail.raw_quantity + updates['raw'],
                })

        return True

    @api.depends('line_ids', 'line_ids.fabric_id', 'line_ids.fabric_detail_id', 'line_ids.state', 'line_ids.length',
                 'line_ids.warehouse_id', 'line_ids.GLM', 'line_ids.GSM')
    def _compute_summaries(self):
        """Compute all summary fields for the shipment, including GLM/GSM metrics."""
        for rec in self:
            # Group lines by Fabric Type (fabric_id)
            fabric_groups = {}
            # Group lines by Fabric Detail (fabric_detail_id)
            detail_groups = {}
            # Group received lines by Warehouse (warehouse_id)
            warehouse_groups = {}

            # Clear existing transient records
            rec.fabric_summary_ids = [(5, 0, 0)]
            rec.fabric_detail_summary_ids = [(5, 0, 0)]
            rec.warehouse_summary_ids = [(5, 0, 0)]

            for line in rec.line_ids.filtered('fabric_id'):
                # 1. Summary by Fabric Type (All Lines)
                fabric_id = line.fabric_id.id
                if fabric_id not in fabric_groups:
                    fabric_groups[fabric_id] = {
                        'total_rolls': 0, 'total_raw_quantity': 0.0,
                        'received_rolls': 0, 'received_quantity': 0.0,
                        'total_glm': 0.0, 'total_gsm': 0.0,
                    }
                fabric_groups[fabric_id]['total_rolls'] += 1
                fabric_groups[fabric_id]['total_raw_quantity'] += line.length
                fabric_groups[fabric_id]['total_glm'] += line.GLM
                fabric_groups[fabric_id]['total_gsm'] += line.GSM

                # 2. Summary by Fabric Detail (Product & Color) (All Lines)
                detail_id = line.fabric_detail_id.id
                if detail_id not in detail_groups:
                    detail_groups[detail_id] = {
                        'fabric_id': fabric_id,
                        'total_rolls': 0, 'total_raw_quantity': 0.0,
                        'received_rolls': 0, 'received_quantity': 0.0,
                        'total_glm': 0.0, 'total_gsm': 0.0
                    }
                detail_groups[detail_id]['total_rolls'] += 1
                detail_groups[detail_id]['total_raw_quantity'] += line.length
                detail_groups[detail_id]['total_glm'] += line.GLM
                detail_groups[detail_id]['total_gsm'] += line.GSM

                if line.state == 'received':
                    # Update received counts for Fabric Type
                    fabric_groups[fabric_id]['received_rolls'] += 1
                    fabric_groups[fabric_id]['received_quantity'] += line.length

                    # Update received counts for Fabric Detail
                    detail_groups[detail_id]['received_rolls'] += 1
                    detail_groups[detail_id]['received_quantity'] += line.length

                    # 3. Summary by Warehouse (Only received items)
                    warehouse_id = line.warehouse_id.id
                    if warehouse_id and warehouse_id not in warehouse_groups:
                        warehouse_groups[warehouse_id] = {
                            'received_rolls': 0,
                            'received_quantity': 0.0,
                            'received_glm': 0.0,  # 💡 Added initialization
                            'received_gsm': 0.0,  # 💡 Added initialization
                        }

                    if warehouse_id:
                        warehouse_groups[warehouse_id]['received_rolls'] += 1
                        warehouse_groups[warehouse_id]['received_quantity'] += line.length
                        # 💡 Aggregate received GLM and GSM
                        warehouse_groups[warehouse_id]['received_glm'] += line.GLM
                        warehouse_groups[warehouse_id]['received_gsm'] += line.GSM

            # Create transient records for display

            # ... (Fabric Summary and Detail Summary creation logic remains the same) ...

            fabric_summary_vals = []
            for fabric_id, data in fabric_groups.items():
                fabric_summary_vals.append({
                    'shipment_id': rec.id,
                    'fabric_id': fabric_id,
                    **data
                })
            rec.fabric_summary_ids = self.env['fabric.shipment.summary'].create(fabric_summary_vals)

            detail_summary_vals = []
            for detail_id, data in detail_groups.items():
                detail_summary_vals.append({
                    'shipment_id': rec.id,
                    'fabric_detail_id': detail_id,
                    **data
                })
            rec.fabric_detail_summary_ids = self.env['fabric.shipment.detail.summary'].create(detail_summary_vals)

            # --- Warehouse Summary (Updated to include GLM/GSM) ---
            warehouse_summary_vals = []
            for warehouse_id, data in warehouse_groups.items():
                warehouse_summary_vals.append({
                    'shipment_id': rec.id,
                    'warehouse_id': warehouse_id,
                    **data
                })
            rec.warehouse_summary_ids = self.env['fabric.shipment.warehouse.summary'].create(warehouse_summary_vals)

    def action_validate_shipment(self):
        self.ensure_one()

        errors = []
        line_number = 1

        for line in self.line_ids:
            try:
                line.action_validate_line()
                if line.state == 'error' and line.error_message:
                    errors.append(f"- السطر {line_number}: {line.error_message}")
            except Exception as e:
                errors.append(f"- السطر {line_number}: {str(e)}")

            line_number += 1

        if errors:
            raise UserError(_("يوجد أخطاء في بنود الشحنة:\n\n") + "\n".join(errors))
        return True

    _sql_constraints = [
        ('shipment_name', 'unique(shipment_name)', '⚠️ الكود يجب أن يكون فريدًا!'),
    ]
