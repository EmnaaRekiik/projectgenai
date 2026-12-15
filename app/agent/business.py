"""Member 4 service port. No invented availability and no direct writes to their tables.

Implement a subclass and override get_business_service when the real services land.
All mutations must use the supplied transaction, no internal commit, and the action id
as an idempotency key. A service must recheck ownership, consent, uniqueness and slots.
"""

from fastapi import HTTPException


class BusinessService:
    available = False

    def list_slots(self, db, *, candidate_id, programme_id):
        raise HTTPException(
            503, "Service de rendez-vous indisponible (intégration métier en attente)"
        )

    def preregister(self, db, *, candidate_id, programme_id, action_id, confirmed_at):
        raise HTTPException(
            503, "Service de préinscription indisponible (intégration métier en attente)"
        )

    def reserve(self, db, *, candidate_id, programme_id, slot_id, action_id, confirmed_at):
        raise HTTPException(
            503, "Service de rendez-vous indisponible (intégration métier en attente)"
        )


def get_business_service():
    from app.agent.business_integrated import IntegratedBusinessService

    return IntegratedBusinessService()
