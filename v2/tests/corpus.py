"""Sample order emails for the parser tests. Synthetic but shaped like the real ones. Each case: a sender/subject/body and what
parse() must get out of it (a subset of fields), or None for things that must NOT be read as orders (newsletters, promos, resets).

Add a case here whenever a real email trips the parser up — that's how 'triple-check' stays true over time."""

CASES = [
    # --- Target ---
    dict(id="target_placed",
         sender="Target <orders@oe1.target.com>",
         subject="Thanks for your order! #902003976659447",
         body="Thanks for your order!\nOrder #902003976659447\n"
              "Pokemon Scarlet & Violet 151 Elite Trainer Box  Qty 1  $49.99\n"
              "Charizard ex Premium Collection  Qty 1  $59.99\n"
              "Subtotal $109.98\nTax $8.81\nShipping $0.00\nOrder total $118.79\n",
         expect=dict(kind="retailer", retailer="Target", order_number="902003976659447", status="placed", total=118.79)),
    dict(id="target_shipped",
         sender="Target <orders@oe1.target.com>",
         subject="Your Target order has shipped",
         body="Good news! Your order has shipped.\nOrder #902003976659447\nCarrier: UPS\nTracking number 1Z999AA10123456784\n",
         expect=dict(retailer="Target", status="shipped", tracking="1Z999AA10123456784", carrier="UPS")),
    dict(id="target_delivered",
         sender="Target <orders@oe1.target.com>",
         subject="Your Target order was delivered",
         body="Your package was delivered.\nOrder #902003976659447\n",
         expect=dict(retailer="Target", status="delivered")),
    dict(id="target_cancelled",
         sender="Target <orders@oe1.target.com>",
         subject="Your Target order was canceled",
         body="We're sorry. Your order #902003976659447 has been canceled. You will not be charged.",
         expect=dict(retailer="Target", status="cancelled")),
    dict(id="target_delayed",
         sender="Target <orders@oe1.target.com>",
         subject="Your Target delivery is delayed",
         body="Heads up: your order #902003976659447 is delayed. New delivery date: Friday.",
         expect=dict(retailer="Target", status="delayed")),

    # --- Walmart ---
    dict(id="walmart_placed",
         sender="Walmart <help@walmart.com>",
         subject="Your order is confirmed",
         body="Thanks for your order.\nOrder number: 2000123456789\nTotal $54.97\n",
         expect=dict(retailer="Walmart", order_number="2000123456789", status="placed", total=54.97)),
    dict(id="walmart_shipped_usps",
         sender="Walmart <help@walmart.com>",
         subject="Your Walmart order has shipped",
         body="Your order number: 2000123456789 has shipped via USPS. Arriving by Friday.\nTracking 9400111899223817286573\n",
         expect=dict(retailer="Walmart", status="shipped", tracking="9400111899223817286573", carrier="USPS")),

    # --- Best Buy (HTML body) ---
    dict(id="bestbuy_placed_html",
         sender="Best Buy <BestBuyInfo@emailinfo.bestbuy.com>",
         subject="Thanks for your order",
         body="<html><body><p>Thanks for your order!</p><p>Order number: BBY01-806123456789</p>"
              "<table><tr><td>Subtotal</td><td>$41.99</td></tr><tr><td>Total</td><td>$44.99</td></tr></table></body></html>",
         expect=dict(retailer="Best Buy", order_number="BBY01-806123456789", status="placed", total=44.99)),

    # --- Amazon ---
    dict(id="amazon_placed",
         sender="Amazon.com <auto-confirm@amazon.com>",
         subject="Your Amazon.com order 112-1234567-1234567",
         body="Thank you for your order.\nOrder # 112-1234567-1234567\nOrder total: $63.74\n",
         expect=dict(retailer="Amazon", order_number="112-1234567-1234567", status="placed", total=63.74)),
    dict(id="amazon_ofd",
         sender="Amazon.com <shipment-tracking@amazon.com>",
         subject="Arriving today: your Amazon package",
         body="Your package with order 112-1234567-1234567 is arriving today.",
         expect=dict(retailer="Amazon", status="out_for_delivery")),
    dict(id="amazon_delivered",
         sender="Amazon.com <shipment-tracking@amazon.com>",
         subject="Delivered: your Amazon package",
         body="Your package was delivered.\nOrder 112-1234567-1234567\n",
         expect=dict(retailer="Amazon", status="delivered")),

    # --- Pokémon Center ---
    dict(id="pkmn_placed",
         sender="Pokémon Center <orders@pokemoncenter.com>",
         subject="Your Pokémon Center order confirmation",
         body="Thanks for your order!\nOrder number: US-1234567\nTotal $119.98\n",
         expect=dict(retailer="Pokémon Center", order_number="US-1234567", status="placed", total=119.98)),

    # --- GameStop ---
    dict(id="gamestop_placed",
         sender="GameStop <orders@email.gamestop.com>",
         subject="Your GameStop order",
         body="Thanks for your order.\nOrder number: 1234567890\n",
         expect=dict(retailer="GameStop", order_number="1234567890", status="placed")),

    # --- Apple via Hide My Email (relayed sender; detected by body marker, not domain) ---
    dict(id="apple_relayed",
         sender="Apple <a1b2c3@privaterelay.appleid.com>",
         subject="We're processing your order",
         body="Thank you for your order with the Apple Store.\nOrder number: W1234567890\n",
         expect=dict(retailer="Apple", order_number="W1234567890", status="placed")),

    # --- Universal / Shopify ---
    dict(id="shopify_universal",
         sender="Elite Trainer Shop <orders@elitetrainershop.com>",
         subject="Order #1053 confirmed",
         body="Thank you for your purchase!\nOrder #1053\nTotal $89.99\nThis shop runs on Shopify.\n",
         expect=dict(kind="universal", retailer="Elite Trainer Shop", order_number="1053", status="placed", total=89.99)),

    # --- Carriers ---
    dict(id="ups_shipped",
         sender="UPS <pkginfo@ups.com>",
         subject="UPS Update: Your package is on the way",
         body="Tracking number 1Z999AA10123456784. Your package is on the way.",
         expect=dict(kind="carrier", carrier="UPS", tracking="1Z999AA10123456784", status="shipped")),
    dict(id="ups_delivered",
         sender="UPS <pkginfo@ups.com>",
         subject="Your UPS package was delivered",
         body="Your package 1Z999AA10123456784 was delivered to the front door.",
         expect=dict(kind="carrier", carrier="UPS", status="delivered")),
    dict(id="fedex_shipped",
         sender="FedEx <TrackingUpdates@fedex.com>",
         subject="Your FedEx shipment is on the way",
         body="Tracking number 794658123456. Your shipment is on the way.",
         expect=dict(kind="carrier", carrier="FedEx", tracking="794658123456", status="shipped")),
    dict(id="usps_shipped",
         sender="USPS <auto-reply@usps.com>",
         subject="USPS expects your package",
         body="Your item has shipped.\nTracking 9400111899223817286573\n",
         expect=dict(kind="carrier", carrier="USPS", tracking="9400111899223817286573", status="shipped")),

    # --- Must NOT be read as orders ---
    dict(id="neg_promo", sender="Target <news@target.com>", subject="Save 30% this weekend!",
         body="Huge deals on toys this weekend. Shop now. Unsubscribe anytime.", expect=None),
    dict(id="neg_reset", sender="Target <security@target.com>", subject="Reset your password",
         body="Click here to reset your Target password. If this wasn't you, ignore this email.", expect=None),
    dict(id="neg_freeship", sender="Walmart <news@walmart.com>", subject="Free shipping all weekend",
         body="Enjoy free shipping on everything. No order needed.", expect=None),
    dict(id="neg_pricedrop", sender="Keepa <alerts@keepa.com>", subject="Price drop!",
         body="An item on your watchlist dropped in price. View it now.", expect=None),
    dict(id="neg_shopify_news", sender="Elite Trainer Shop <news@elitetrainershop.com>", subject="New sets in stock!",
         body="Check out our new arrivals. Powered by Shopify. Unsubscribe.", expect=None),
]
