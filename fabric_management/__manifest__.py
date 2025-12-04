{
    'name': "Fabric Management System",
    'author': "Logica Nessim",
    'category': '',
    'version': '17.0.0.1.0',
    "license": "LGPL-3",
    'depends': ['base', 'mail', 'product', 'stock', 'sale_management'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'views/base_menu.xml',
        'views/fabric_view.xml',
        'views/fabric_details_view.xml',
        'views/warehouse_view.xml',
        'views/shipment_view.xml',
        'views/fabric_sale_views.xml',
        'views/shipment_item_view.xml',
        'views/payment_method_view.xml',
        'views/client_views.xml',
        # 'views/sales_view.xml'
    ],
    'application': True,
}
