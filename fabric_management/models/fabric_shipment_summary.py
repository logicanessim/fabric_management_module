from odoo import models, fields, api, _


# --- Transient Models for Shipment Summaries ---

class FabricShipmentSummary(models.TransientModel):
    """
    Transient model to group shipment lines by Fabric Type for display
    on the 'fabric.shipment' form view.
    """
    _name = 'fabric.shipment.summary'
    _description = 'Shipment Summary by Fabric Type'

    # The field linking this transient record back to the main shipment record
    shipment_id = fields.Many2one('fabric.shipment', string='Shipment')

    fabric_id = fields.Many2one('fabric', string=_('Fabric Type'), readonly=True)
    total_rolls = fields.Integer(string=_('Total Rolls'), readonly=True)
    total_raw_quantity = fields.Float(string=_('Total Raw Quantity'), readonly=True, digits=(0, 3))

    # Aggregated fields from shipment lines
    received_rolls = fields.Integer(string=_('Received Rolls'), readonly=True)
    received_quantity = fields.Float(string=_('Received Quantity'), readonly=True, digits=(0, 3))

    # GLM/GSM
    total_glm = fields.Float(string=_('Total GLM'), readonly=True, digits=(0, 4))
    total_gsm = fields.Float(string=_('Total GSM'), readonly=True, digits=(0, 4))


class FabricShipmentDetailSummary(models.TransientModel):
    """
    Transient model to group shipment lines by Fabric Detail (Color) for display
    on the 'fabric.shipment' form view.
    """
    _name = 'fabric.shipment.detail.summary'
    _description = 'Shipment Summary by Fabric Detail (Color)'

    # The field linking this transient record back to the main shipment record
    shipment_id = fields.Many2one('fabric.shipment', string='Shipment')

    fabric_detail_id = fields.Many2one('fabric.detail', string=_('Fabric Detail'), readonly=True)
    fabric_id = fields.Many2one(
        related='fabric_detail_id.fabric_id',
        string=_('Fabric Type'),
        readonly=True,
        store=False
    )
    total_rolls = fields.Integer(string=_('Total Rolls'), readonly=True)
    total_raw_quantity = fields.Float(string=_('Total Raw Quantity'), readonly=True, digits=(0, 3))

    # Aggregated fields from shipment lines
    received_rolls = fields.Integer(string=_('Received Rolls'), readonly=True)
    received_quantity = fields.Float(string=_('Received Quantity'), readonly=True, digits=(0, 3))

    # 💡 NEW FIELDS FOR GLM/GSM
    total_glm = fields.Float(string=_('Total GLM'), readonly=True, digits=(0, 4))
    total_gsm = fields.Float(string=_('Total GSM'), readonly=True, digits=(0, 4))


class FabricShipmentWarehouseSummary(models.TransientModel):
    """
    Transient model to group received shipment lines by Warehouse for display
    on the 'fabric.shipment' form view.
    """
    _name = 'fabric.shipment.warehouse.summary'
    _description = 'Shipment Summary by Warehouse'

    # The field linking this transient record back to the main shipment record
    shipment_id = fields.Many2one('fabric.shipment', string='Shipment')

    warehouse_id = fields.Many2one('fabric.warehouse', string=_('Warehouse'), readonly=True)

    # Aggregated fields from shipment lines
    received_rolls = fields.Integer(string=_('Received Rolls'), readonly=True)
    received_quantity = fields.Float(string=_('Received Quantity'), readonly=True, digits=(0, 3))

    # 💡 ADDED FIELDS FOR GLM/GSM AGGREGATION
    received_glm = fields.Float(string=_('Received GLM'), readonly=True, digits=(0, 4))
    received_gsm = fields.Float(string=_('Received GSM'), readonly=True, digits=(0, 4))
