"""Static MCP resources for CakeMate."""

from typing import Any

from fastmcp import FastMCP

from app.models.models import TaskPhase
from app.services.budget_service import DEFAULT_BUDGET_CATEGORIES

VENDOR_CATEGORIES = [
    "Wedding Planner",
    "Venue",
    "Catering & Bar",
    "Photography & Video",
    "Music & Entertainment",
    "Flowers & Decorations",
    "Attire & Beauty",
    "Stationery & Invitations",
    "Transportation",
    "Cake & Desserts",
    "Officiant",
    "Rentals",
]

PLANNING_TIPS: dict[str, dict[str, Any]] = {
    "budgeting": {
        "title": "Wedding budgeting tips",
        "summary": "Build a realistic plan early and track commitments before spending accelerates.",
        "tips": [
            "Set category targets before booking vendors so quotes are easier to evaluate.",
            "Record deposits and final balances separately to avoid surprise cash-flow gaps.",
            "Review over-budget categories first and trim lower-priority line items before adding new ones.",
            "Track family contributions alongside expenses so your true remaining balance stays accurate.",
        ],
    },
    "venue-search": {
        "title": "Venue search tips",
        "summary": "Venues influence budget, guest count, and timeline more than any other decision.",
        "tips": [
            "Confirm guest capacity, rain backup plans, and ceremony/reception logistics before comparing price alone.",
            "Ask what is included in the base fee versus required add-ons like rentals, catering, or staffing.",
            "Compare accessibility, parking, and travel time for the guest mix you expect.",
            "Request sample contracts early so cancellation terms and payment schedules are clear.",
        ],
    },
    "guest-list": {
        "title": "Guest list tips",
        "summary": "A clean guest list keeps venue, catering, stationery, and seating decisions aligned.",
        "tips": [
            "Finalize household names and head counts before sending save-the-dates or collecting RSVPs.",
            "Track missing emails, addresses, and meal details early so follow-up is easier later.",
            "Review pending RSVPs in batches and follow up with households that are blocking final headcount.",
            "Keep side labels consistent so seating suggestions and summary views stay useful.",
        ],
    },
    "vendor-negotiation": {
        "title": "Vendor negotiation tips",
        "summary": "Structured comparisons help you negotiate confidently without losing scope details.",
        "tips": [
            "Collect comparable quotes with the same package assumptions before negotiating price.",
            "Ask whether upgrades, overtime, travel, taxes, or service fees are included.",
            "Use timing flexibility, weekday dates, or bundled services as negotiation levers.",
            "Document verbal promises in writing before paying a deposit or moving a vendor to booked.",
        ],
    },
    "timeline": {
        "title": "Wedding timeline tips",
        "summary": "Good timelines reduce last-minute stress by sequencing decisions before they become urgent.",
        "tips": [
            "Prioritize overdue tasks first, then items due within the next two weeks.",
            "Book high-demand vendors early if your wedding is within the 8-12 month planning window.",
            "Tie invitation, RSVP, and seating milestones to the final catering headcount deadline.",
            "Recalculate due dates whenever the wedding date changes so template tasks stay meaningful.",
        ],
    },
    "seating": {
        "title": "Seating tips",
        "summary": "Seat confirmed attendees with both capacity and guest relationships in mind.",
        "tips": [
            "Do not start final seating until RSVP statuses are mostly stable and table counts are realistic.",
            "Group households and mobility needs first, then balance sides or social dynamics table by table.",
            "Check dietary mixes per table so catering and service teams can handle exceptions smoothly.",
            "Resolve large parties and head-count-heavy groups early because they limit remaining flexibility.",
        ],
    },
}


def register_resources(mcp: FastMCP) -> None:
    """Register CakeMate MCP resources on the provided server."""

    @mcp.resource(
        "resource://wedding/categories",
        name="wedding-categories",
        description="Valid budget categories, vendor categories, and timeline phases for CakeMate.",
    )
    def wedding_categories() -> dict[str, list[str]]:
        """Return valid reference categories for budget, vendors, and the planning timeline."""
        return {
            "budget_categories": DEFAULT_BUDGET_CATEGORIES,
            "vendor_categories": VENDOR_CATEGORIES,
            "timeline_phases": [phase.value for phase in TaskPhase],
        }

    @mcp.resource(
        "resource://wedding/tips/{topic}",
        name="wedding-planning-tips",
        description="Planning best practices for budgeting, venue search, guest lists, negotiation, timeline, and seating.",
    )
    def wedding_tips(topic: str) -> dict[str, Any]:
        """Return pre-authored wedding planning tips for a supported topic."""
        normalized_topic = topic.strip().lower()
        tip_set = PLANNING_TIPS.get(normalized_topic)
        if tip_set is None:
            return {
                "topic": normalized_topic,
                "error": "Unknown topic",
                "available_topics": sorted(PLANNING_TIPS),
            }
        return {
            "topic": normalized_topic,
            "available_topics": sorted(PLANNING_TIPS),
            **tip_set,
        }
