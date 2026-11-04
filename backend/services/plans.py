"""The one place where SaaS plans are defined (prices, limits, features).

The frontend (landing page, registration, "Mon abonnement", SaaS console) reads this
catalogue through GET /api/plans: never copy a price or a limit elsewhere.
"""

# Ordered from the smallest to the largest plan.
PLANS = {
    "freemium": {
        "name": "Freemium", "monthly_price": 0, "student_limit": 50, "public": True,
        "features": ["Jusqu'à 50 élèves", "Notes, absences et bulletins", "Espace parents et élèves"],
    },
    "basic": {
        "name": "Basic", "monthly_price": 45_000, "student_limit": 200, "public": True, "recommended": True,
        "features": ["Jusqu'à 200 élèves", "Caisse, frais et reçus", "Paiement en ligne des familles",
                     "Messages et SMS aux parents", "Indicateur de risque de décrochage"],
    },
    "premium": {
        "name": "Premium", "monthly_price": 90_000, "student_limit": 1000, "public": True,
        "features": ["Jusqu'à 1 000 élèves", "Toutes les fonctionnalités", "Support prioritaire"],
    },
    "entreprise": {
        "name": "Entreprise", "monthly_price": None, "student_limit": 10_000, "public": False,
        "features": ["Au-delà de 1 000 élèves", "Tarif sur devis"],
    },
}

PAID_PLANS = {code for code, p in PLANS.items() if p["monthly_price"]}
SELF_SERVE_PLANS = {code for code in PAID_PLANS if PLANS[code]["public"]}  # payable from "Mon abonnement"
PLAN_LIMITS = {code: p["student_limit"] for code, p in PLANS.items()}

DURATIONS = (1, 3, 6, 12)  # months that can be paid at once
TRIAL_DAYS = 30            # a paid plan starts with a free trial
GRACE_DAYS = 7             # after expiry: full access with a warning, then read-only
REMINDER_DAYS = (7, 3, 1)  # reminders to the director before expiry


def plan_name(code: str) -> str:
    return PLANS.get(code, {}).get("name", code)


def quote(plan: str, months: int) -> int:
    """Amount (FCFA) to pay for `months` of a self-serve plan."""
    if plan not in SELF_SERVE_PLANS:
        raise ValueError("Forfait inconnu ou non disponible en ligne.")
    if months not in DURATIONS:
        raise ValueError("Durée invalide.")
    return PLANS[plan]["monthly_price"] * months


def catalogue() -> dict:
    return {
        "plans": [{"code": code, **{k: v for k, v in p.items()}} for code, p in PLANS.items()],
        "durations": list(DURATIONS),
        "trial_days": TRIAL_DAYS,
        "grace_days": GRACE_DAYS,
    }
