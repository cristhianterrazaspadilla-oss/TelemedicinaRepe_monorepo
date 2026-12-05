from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db

from . import service
from .dependencies import BookingActor, booking_actor
from .schemas import BookingResponse, ConfirmProposal, Receipt, Search, SelectOption, TurnMessage

router = APIRouter(prefix="/api/v1/asistente/reservas", tags=["CU38 Reserva conversacional"])


@router.post("", response_model=BookingResponse, status_code=201)
def open_booking(actor: BookingActor = Depends(booking_actor), db: Session = Depends(get_db)):
    return service.open_conversation(db, actor)


@router.get("/{conversation_id}", response_model=BookingResponse)
def get_booking(conversation_id: UUID, actor: BookingActor = Depends(booking_actor), db: Session = Depends(get_db)):
    return service.read_conversation(db, actor, conversation_id)


@router.delete("/{conversation_id}", status_code=204)
def close_booking(conversation_id: UUID, actor: BookingActor = Depends(booking_actor), db: Session = Depends(get_db)):
    service.close_conversation(db, actor, conversation_id)
    return Response(status_code=204)


@router.post("/{conversation_id}/mensaje", response_model=BookingResponse)
def booking_message(conversation_id: UUID, body: TurnMessage, actor: BookingActor = Depends(booking_actor),
                    db: Session = Depends(get_db)):
    return service.message(db, actor, conversation_id, body.revision, body.mensaje)


@router.post("/{conversation_id}/buscar", response_model=BookingResponse)
def booking_search(conversation_id: UUID, body: Search, actor: BookingActor = Depends(booking_actor),
                   db: Session = Depends(get_db)):
    return service.search(db, actor, conversation_id, body.revision, body.preferencias)


@router.post("/{conversation_id}/propuesta", response_model=BookingResponse)
def booking_proposal(conversation_id: UUID, body: SelectOption, actor: BookingActor = Depends(booking_actor),
                     db: Session = Depends(get_db)):
    return service.propose(db, actor, conversation_id, body.revision, body.opcion_id)


@router.post("/{conversation_id}/confirmar", response_model=Receipt)
def confirm_booking(conversation_id: UUID, body: ConfirmProposal, actor: BookingActor = Depends(booking_actor),
                    db: Session = Depends(get_db)):
    return service.confirm(db, actor, conversation_id, body.propuesta_id)
