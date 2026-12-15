"""Allowlisted tools and explicit policy, independent of LLM instructions."""

from dataclasses import dataclass

from pydantic import BaseModel
from sqlalchemy import select

from app.agent.contracts import (
    BookArgs,
    EmptyArgs,
    PreregisterArgs,
    ProfileArgs,
    ProgrammeArgs,
    SaveProfileArgs,
    SearchArgs,
    SlotsArgs,
)
from app.agent.models import AgentToolConfig


@dataclass(frozen=True)
class Tool:
    schema: type[BaseModel]
    description: str
    source: str
    candidate_only: bool = False
    write: bool = False
    demo_capable: bool = False


TOOLS = {
    "ask_official_documents": Tool(
        EmptyArgs,
        "Answer questions about official documents, regulations, deadlines, student life or other published information. No arguments; never perform an action.",
        "rag",
    ),
    "search_programmes": Tool(
        SearchArgs,
        "Find programmes by title/code/domain, institution or level.",
        "catalogue",
        demo_capable=True,
    ),
    "get_programme_details": Tool(
        ProgrammeArgs, "Read programme and courses/specializations.", "catalogue", demo_capable=True
    ),
    "get_admission_requirements": Tool(
        ProgrammeArgs,
        "Read published admission and prerequisite rules.",
        "catalogue",
        demo_capable=True,
    ),
    "get_tuition": Tool(
        ProgrammeArgs, "Read currently valid tuition fees.", "catalogue", demo_capable=True
    ),
    "get_payment_terms": Tool(ProgrammeArgs, "Read payment terms.", "catalogue", demo_capable=True),
    "orientation": Tool(
        ProfileArgs,
        "Collect profile progressively and compare available programmes.",
        "catalogue",
        demo_capable=True,
    ),
    "get_profile": Tool(
        EmptyArgs, "Read own confirmed academic profile.", "profile", candidate_only=True
    ),
    "save_profile": Tool(
        SaveProfileArgs,
        "Prepare an explicit confirmation to save own profile.",
        "profile",
        candidate_only=True,
        write=True,
    ),
    "prepare_preregistration": Tool(
        PreregisterArgs,
        "Prepare preregistration recap for a chosen programme.",
        "business",
        candidate_only=True,
        write=True,
    ),
    "list_appointment_slots": Tool(
        SlotsArgs, "Read slots from the appointment service.", "business", candidate_only=True
    ),
    "book_appointment": Tool(
        BookArgs,
        "Prepare a reservation for a real available slot.",
        "business",
        candidate_only=True,
        write=True,
    ),
}


def configuration(db, name, *, lock=False):
    tool = TOOLS[name]
    stmt = select(AgentToolConfig).where(AgentToolConfig.tool == name)
    if lock:
        stmt = stmt.with_for_update()
    row = db.scalar(stmt)
    return {
        "tool": name,
        "source": tool.source,
        "candidate_only": tool.candidate_only,
        "requires_confirmation": tool.write,
        "enabled": row.enabled if row else True,
        "institutions": sorted(row.institutions) if row else ["IIT", "ISB"],
        "allow_demo": row.allow_demo if row else tool.demo_capable,
    }


def allowed(conf, *, candidate, demo):
    return (
        conf["enabled"]
        and (candidate or not conf["candidate_only"])
        and (not demo or conf["allow_demo"])
    )
