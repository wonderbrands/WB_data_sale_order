# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class SaleOrderShippingGuide(models.Model):
    _name = 'sale.order.shipping.guide'
    _description = 'Guía de envío por caja / componente'
    _order = 'sequence, id'
    _rec_name = 'name'

    _DATABOT_LOGIN = 'data-bot@somos-reyes.com'
    _WRITER_GROUP_XMLID = 'WB_data_sale_order.group_shipping_guide_writer'

    order_id = fields.Many2one(
        'sale.order',
        string="Orden de Venta",
        required=True,
        ondelete='cascade',
        index=True,
    )
    sequence = fields.Integer(string="#", default=10)
    name = fields.Char(string="Nombre", compute="_compute_name", store=True)
    box_label = fields.Char(string="Caja / Componente", help="Ej. Caja 1 de 3")
    product_id = fields.Many2one('product.product', string="Producto / SKU")
    package_sku = fields.Char(
        related='product_id.default_code',
        string="SKU",
        readonly=True,
        store=True,
    )
    tracking_number = fields.Char(string="No. de tracking")
    currency_id = fields.Many2one(
        'res.currency',
        related='order_id.currency_id',
        store=True,
        readonly=True,
    )
    guide_cost = fields.Monetary(
        string="Costo de guía",
        currency_field='currency_id',
        default=0.0,
    )
    guide_tax = fields.Monetary(
        string="IVA de guía (16%)",
        compute='_compute_guide_amounts',
        store=True,
        currency_field='currency_id',
    )
    guide_total = fields.Monetary(
        string="Total de guía",
        compute='_compute_guide_amounts',
        store=True,
        currency_field='currency_id',
    )

    @api.depends('product_id', 'product_id.name', 'product_id.default_code', 'box_label')
    def _compute_name(self):
        for rec in self:
            if rec.product_id:
                if rec.product_id.default_code:
                    rec.name = f"{rec.product_id.name} [{rec.product_id.default_code}]"
                else:
                    rec.name = rec.product_id.name or ''
            else:
                rec.name = rec.box_label or ''

    @api.depends('guide_cost', 'currency_id')
    def _compute_guide_amounts(self):
        for rec in self:
            cost = rec.guide_cost or 0.0
            raw_tax = cost * 0.16
            tax = rec.currency_id.round(raw_tax) if rec.currency_id else round(raw_tax, 2)
            total = rec.currency_id.round(cost + tax) if rec.currency_id else round(cost + tax, 2)
            rec.guide_tax = tax
            rec.guide_total = total

    @api.model
    def _assign_shipping_guide_writer_to_databot(self):
        """Asigna a DataBot el grupo de escritura para sale.order.shipping.guide."""
        group = self.env.ref(self._WRITER_GROUP_XMLID, raise_if_not_found=False)
        databot = self.env['res.users'].sudo().with_context(active_test=False).search(
            [('login', '=', self._DATABOT_LOGIN)],
            limit=1,
        )
        if group and databot and group not in databot.groups_id:
            databot.write({'groups_id': [(4, group.id)]})
            _logger.info("Grupo %s asignado a %s (id=%s)", self._WRITER_GROUP_XMLID, databot.login, databot.id)


class SaleOrderShippingGuides(models.Model):
    _inherit = 'sale.order'

    shipping_guide_ids = fields.One2many(
        'sale.order.shipping.guide',
        'order_id',
        string="Guías de envío por caja / componente",
    )
    guide_subtotal = fields.Monetary(
        string="Subtotal guías",
        compute='_compute_guide_totals',
        store=True,
        currency_field='currency_id',
    )
    guide_tax_total = fields.Monetary(
        string="IVA guías 16%",
        compute='_compute_guide_totals',
        store=True,
        currency_field='currency_id',
    )
    guide_grand_total = fields.Monetary(
        string="Total de envío",
        compute='_compute_guide_totals',
        store=True,
        currency_field='currency_id',
    )

    @api.depends(
        'shipping_guide_ids.guide_cost',
        'shipping_guide_ids.guide_tax',
        'shipping_guide_ids.guide_total',
        'currency_id',
    )
    def _compute_guide_totals(self):
        for order in self:
            subtotal = sum(order.shipping_guide_ids.mapped('guide_cost'))
            tax_total = sum(order.shipping_guide_ids.mapped('guide_tax'))
            grand_total = sum(order.shipping_guide_ids.mapped('guide_total'))
            if order.currency_id:
                subtotal = order.currency_id.round(subtotal)
                tax_total = order.currency_id.round(tax_total)
                grand_total = order.currency_id.round(grand_total)
            order.guide_subtotal = subtotal
            order.guide_tax_total = tax_total
            order.guide_grand_total = grand_total
