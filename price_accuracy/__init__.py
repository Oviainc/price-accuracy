"""Price Accuracy: Prix en Rayon Prouvé.

Reads one chain's flyer, shelf-tag captures, till records and
scanning-code claims on record from CSV files, and holds every
price a shopper can see against the price the flyer promised:
a shelf tag that differs from the flyer price in force, a till
price above the flyer price (a proven overcharge), a till
price below it (margin leaking, noted separately and never
mixed into claim dollars), a paid claim whose records show no
mismatch behind it, and a proven overcharge no claim ever
answered inside the claim window. Corrections are proven, not
assumed: a tag flag cures only on a later capture at the
correct price, a till flag only on a later till record at the
correct price. Open items are staged per store for chasing,
and a dated register is kept in Markdown and JSON. Local
only: files in, files out, nothing is sent anywhere and no
point-of-sale system is called.
"""

__version__ = "0.1.0"
