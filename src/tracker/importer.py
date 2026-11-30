from decimal import Decimal, InvalidOperation


def phrase_amount(amount):
    try:
        amount = amount.replace(",", "")
        amount = Decimal(amount)
        phrase_amount = int(amount * 100)
        if phrase_amount % 1 != 0 or (phrase_amount < 0):
            raise ValueError
        else:
            return phrase_amount
    except (ValueError, InvalidOperation):
        raise ValueError
