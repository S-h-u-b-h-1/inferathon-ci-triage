def free_shipping(subtotal: int) -> bool:
    return subtotal >= 100


def surcharge(total: int) -> int:
    return total + 5


def pickup_notice(name: str) -> str:
    return f"Pickup for {name}"
