from decimal import Decimal, ROUND_DOWN

TWO_PLACES = Decimal("0.01")

def calculate_expense_splits(total_amount, split_type, member_inputs):
    """
    member_inputs: list of dicts [{"user_id": int, "value": str/float/None}]
    Returns: dict {user_id: Decimal('0.00')}
    """
    total = Decimal(str(total_amount)).quantize(TWO_PLACES)
    if total <= 0:
        raise ValueError("Expense amount must be greater than zero.")
    if not member_inputs:
        raise ValueError("Select at least one member to split the expense.")

    splits = {}

    if split_type == "equal":
        n = len(member_inputs)
        base_share = (total / Decimal(n)).quantize(TWO_PLACES, rounding=ROUND_DOWN)
        remainder = total - (base_share * n)
        for idx, item in enumerate(member_inputs):
            uid = int(item["user_id"])
            splits[uid] = base_share + (remainder if idx == 0 else Decimal("0.00"))

    elif split_type == "exact":
        running_sum = Decimal("0.00")
        for item in member_inputs:
            uid = int(item["user_id"])
            val = Decimal(str(item.get("value") or 0)).quantize(TWO_PLACES)
            if val < 0:
                raise ValueError("Exact amounts cannot be negative.")
            splits[uid] = val
            running_sum += val
        if running_sum != total:
            raise ValueError(f"Exact amounts ({running_sum:.2f}) must equal total ({total:.2f}).")

    elif split_type == "percentage":
        pct_sum = Decimal("0.00")
        raw_items = []
        for item in member_inputs:
            uid = int(item["user_id"])
            pct = Decimal(str(item.get("value") or 0))
            if pct < 0:
                raise ValueError("Percentages cannot be negative.")
            pct_sum += pct
            raw_items.append((uid, pct))

        if pct_sum != Decimal("100"):
            raise ValueError(f"Percentages must add up to 100% (currently {pct_sum}%).")

        allocated = Decimal("0.00")
        for idx, (uid, pct) in enumerate(raw_items):
            if idx == len(raw_items) - 1:
                splits[uid] = total - allocated
            else:
                share = (total * pct / Decimal("100")).quantize(TWO_PLACES, rounding=ROUND_DOWN)
                splits[uid] = share
                allocated += share

    elif split_type == "shares":
        total_shares = Decimal("0")
        raw_items = []
        for item in member_inputs:
            uid = int(item["user_id"])
            sh = Decimal(str(item.get("value") or 0))
            if sh < 0:
                raise ValueError("Shares cannot be negative.")
            total_shares += sh
            raw_items.append((uid, sh))

        if total_shares <= 0:
            raise ValueError("Total shares must be greater than zero.")

        allocated = Decimal("0.00")
        for idx, (uid, sh) in enumerate(raw_items):
            if idx == len(raw_items) - 1:
                splits[uid] = total - allocated
            else:
                share = (total * sh / total_shares).quantize(TWO_PLACES, rounding=ROUND_DOWN)
                splits[uid] = share
                allocated += share
    else:
        raise ValueError("Invalid split type.")

    return splits
