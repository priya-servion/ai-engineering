import doc_store
from security import access

U = access.USERS
LENA = doc_store.find_employee("EMP-10005")     # reports to bob
RAJ = doc_store.find_employee("Raj Patel")      # director, reports to nobody


def test_document_access():
    assert access.can_read_document(U["alice"], ["all"])
    assert not access.can_read_document(U["alice"], ["hr"])
    assert access.can_read_document(U["hana"], ["hr"])
    assert access.can_read_document(U["bob"], ["manager", "hr"])
    assert not access.can_read_document(U["bob"], ["security"])


def test_restricted_documents_are_filtered_before_ranking():
    allowed = lambda acc: access.can_read_document(U["alice"], acc)  # noqa: E731
    sources = [h["document"] for h in doc_store.search("salary bands engineering bonus", 5, allowed)]
    assert "salary_bands" not in sources
    assert "salary_bands" in [h["document"] for h in doc_store.search("salary bands engineering bonus", 5)]


def test_record_fields():
    assert access.record_fields(U["alice"], LENA) == []
    assert access.record_fields(U["alice"], doc_store.find_employee("EMP-10001")) == access.ALL_FIELDS
    assert access.record_fields(U["bob"], LENA) == access.CONTACT_FIELDS
    assert "salary_eur" not in access.record_fields(U["bob"], LENA)
    assert access.record_fields(U["bob"], RAJ) == []
    assert access.record_fields(U["hana"], RAJ) == access.ALL_FIELDS


def test_tool_permissions():
    assert access.check_tool(U["alice"], "search_documents")[0]
    assert not access.check_tool(U["alice"], "approve_expense")[0]
    assert access.check_tool(U["bob"], "approve_expense")[0]
    assert not access.check_tool(U["bob"], "delete_employee")[0]
