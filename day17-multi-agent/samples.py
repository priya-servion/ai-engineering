"""Customer requests used for the sample runs (made up)."""

SAMPLES = {
    "hr_assistant": (
        "We want an internal HR assistant that answers employee questions from our 200 policy PDFs. "
        "It must run on-prem because the documents include salary bands. Pilot with 50 employees in 6 weeks, "
        "answers should show which policy they come from."
    ),
    "support_agent": (
        "Build an agent for our support team that reads a customer ticket, looks up the order in our system "
        "and drafts a reply email. Agents must approve every email before it is sent. "
        "Tickets come in English and German."
    ),
    "sales_mcp": (
        "Our sales team uses an AI desktop assistant. We want it to read product specs and pricing from our "
        "internal catalogue through an MCP server, read-only, with an audit log of what was looked up."
    ),
}
