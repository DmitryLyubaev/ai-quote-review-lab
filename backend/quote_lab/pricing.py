from .models import Catalogue, LineSelection, Product, Quote, QuoteLine

PACKAGING_CATALOGUE = Catalogue(
    version="packaging-v1",
    products=[
        Product(sku="CTN-STD", name="Standard cartons", unit_price_cents=1200),
        Product(sku="CTN-HEAVY", name="Heavy-duty cartons", unit_price_cents=1650),
        Product(sku="TAPE-KRAFT", name="Kraft tape rolls", unit_price_cents=480),
    ],
    volume_minimum=25,
    discount_percent=10,
    discount_skus=["CTN-STD", "CTN-HEAVY"],
    tax_percent=10,
)


def percent_in_cents(cents: int, percent: int) -> int:
    """Round nonnegative integer percent calculations half up to a cent."""
    return (cents * percent + 50) // 100


def calculate_quote(catalogue: Catalogue, selections: list[LineSelection]) -> Quote:
    products = {product.sku: product for product in catalogue.products}
    lines: list[QuoteLine] = []
    for selection in selections:
        product = products[selection.sku]
        subtotal = product.unit_price_cents * selection.quantity
        eligible = (
            selection.quantity >= catalogue.volume_minimum
            and product.sku in catalogue.discount_skus
        )
        discount = percent_in_cents(subtotal, catalogue.discount_percent) if eligible else 0
        lines.append(QuoteLine(
            **product.model_dump(),
            quantity=selection.quantity,
            subtotal_cents=subtotal,
            discount_cents=discount,
            net_cents=subtotal - discount,
        ))

    subtotal = sum(line.subtotal_cents for line in lines)
    discount = sum(line.discount_cents for line in lines)
    net = subtotal - discount
    tax = percent_in_cents(net, catalogue.tax_percent)
    return Quote(
        catalogue_version=catalogue.version,
        lines=lines,
        subtotal_cents=subtotal,
        discount_cents=discount,
        net_cents=net,
        tax_cents=tax,
        total_cents=net + tax,
        discount_percent=catalogue.discount_percent,
        volume_minimum=catalogue.volume_minimum,
        tax_percent=catalogue.tax_percent,
    )
