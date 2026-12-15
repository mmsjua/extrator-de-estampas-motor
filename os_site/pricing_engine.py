"""Motor isolado de precificação DSTAK. Não altera pedidos ou banco existente."""
from decimal import Decimal, ROUND_HALF_UP

def money(value):
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0:
        raise ValueError("Preço inválido")
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def quote(unit_price, quantity, tiers=(), selection="special"):
    """tiers: [{"min_quantity":10,"unit_price":"35.00"}, ...].
    A faixa de maior mínimo <= quantidade prevalece. Sem faixa, preço cheio.
    selection: 'full' ou 'special'. Retorna valores como strings decimais.
    """
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        raise ValueError("Quantidade deve ser inteiro positivo")
    base = money(unit_price)
    valid = []
    seen = set()
    for tier in tiers:
        minimum = tier["min_quantity"]
        if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 1 or minimum in seen:
            raise ValueError("Faixa inválida ou duplicada")
        seen.add(minimum)
        valid.append((minimum, money(tier["unit_price"])))
    eligible = [x for x in valid if x[0] <= quantity]
    special_unit = max(eligible, key=lambda x:x[0])[1] if eligible else base
    if selection not in ("full", "special"):
        raise ValueError("Seleção inválida")
    full_total = base * quantity
    special_total = special_unit * quantity
    chosen_total = full_total if selection == "full" else special_total
    return {
        "quantity": quantity,
        "full_unit_price": str(base),
        "special_unit_price": str(special_unit),
        "full_total": str(full_total),
        "special_total": str(special_total),
        "selected_price_type": selection,
        "selected_total": str(chosen_total),
        "savings": str(full_total - chosen_total),
    }
