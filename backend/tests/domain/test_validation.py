import pytest

from paperline.domain.graph import Graph
from paperline.domain.validation import Issue, validate_graph
from tests.graphs import (
    APPROVAL,
    DESTINATION,
    EXTRACT,
    MANUAL,
    READ,
    START,
    WEBHOOK,
    branch,
    graph,
    invoice,
    record,
    ref,
)


def errors(value: Graph) -> dict[str, list[str]]:
    return {i.code: i.node_ids for i in validate_graph(value) if i.severity == "error"}


def warnings(value: Graph) -> list[Issue]:
    return [issue for issue in validate_graph(value) if issue.severity == "warning"]


def test_the_reference_graph_is_valid() -> None:
    assert errors(invoice()) == {}


def test_an_empty_graph_needs_a_trigger() -> None:
    assert errors(graph({})) == {"NO_TRIGGER": []}


def test_a_cycle_names_its_nodes_and_not_the_ones_behind_it() -> None:
    value = graph(
        {"start": MANUAL, "a": record(), "b": record(), "c": record()},
        "start.out > a", "a.out > b", "b.out > a", "b.out > c",
    )  # fmt: skip
    assert errors(value) == {"CYCLE": ["a", "b"]}


def test_a_node_connected_to_itself_is_a_cycle() -> None:
    value = graph({"start": MANUAL, "a": record()}, "start.out > a", "a.out > a")
    assert errors(value) == {"CYCLE": ["a"]}


def test_two_paths_that_meet_again_are_not_a_cycle() -> None:
    value = graph(
        {"start": MANUAL, "a": record(), "b": record(), "c": record()},
        "start.out > a", "start.out > b", "a.out > c", "b.out > c",
    )  # fmt: skip
    assert errors(value) == {}


def test_all_problems_are_reported_at_once() -> None:
    value = graph(
        {
            "start": START,
            "second": MANUAL,
            "alone": record(),
            "odd": ("robot", {}),
            "read": ("document.read", {"unknown": 1}),
        },
        "start.out > read", "start.nowhere > odd", "start.out > ghost", "read.out > start",
        "second.out > read", "second.out > read",
    )  # fmt: skip
    # The loop through the start hides checks that need an order, so it is tested separately.
    assert set(errors(value)) == {
        "CYCLE", "SEVERAL_TRIGGERS", "UNKNOWN_TYPE", "INVALID_SETTINGS", "UNKNOWN_PORT",
        "UNKNOWN_NODE", "TRIGGER_HAS_INPUT", "DUPLICATE_EDGE",
    }  # fmt: skip


def test_a_node_without_a_way_to_it_is_unreachable() -> None:
    value = graph(
        {"start": MANUAL, "a": record(), "alone": record(), "behind": record()},
        "start.out > a", "alone.out > behind",
    )  # fmt: skip
    assert [i.node_ids for i in validate_graph(value) if i.code == "UNREACHABLE"] == [
        ["alone"],
        ["behind"],
    ]


def test_a_problem_in_the_settings_has_a_path_for_the_form() -> None:
    value = graph(
        {"start": MANUAL, "check": ("validate", {"rules": [{"kind": "decimal_range"}]})},
        "start.out > check",
    )
    issue = next(i for i in validate_graph(value) if i.code == "INVALID_SETTINGS")
    assert issue.path[:2] == ["rules", 0]


@pytest.mark.parametrize(
    ("config", "code"),
    [
        ({"x": ref("later.record_id")}, "REFERENCE_NOT_BEFORE"),
        ({"x": ref("a.record_id")}, "REFERENCE_NOT_BEFORE"),
        ({"x": ref("ghost.record_id")}, "UNKNOWN_REFERENCE"),
        ({"x": ref("start.price")}, "UNKNOWN_FIELD"),
    ],
)
def test_references_must_point_to_an_existing_earlier_field(
    config: dict[str, object], code: str
) -> None:
    value = graph(
        {"start": MANUAL, "a": record(**config), "later": record()},
        "start.out > a", "a.out > later",
    )  # fmt: skip
    assert set(errors(value)) == {code}


def test_branches_have_one_port_per_case() -> None:
    nodes = {"start": MANUAL, "choose": branch(), "a": record(), "b": record()}
    good = graph(nodes, "start.out > choose", "choose.high > a", "choose.else > b")
    bad = graph(nodes, "start.out > choose", "choose.low > a", "choose.else > b")
    assert errors(good) == {}
    assert set(errors(bad)) == {"UNKNOWN_PORT"}


def test_using_a_node_that_can_be_skipped_is_a_warning() -> None:
    value = graph(
        {
            "start": MANUAL,
            "choose": branch(),
            "a": record(),
            "end": record(id=ref("a.record_id")),
        },
        "start.out > choose", "choose.high > a", "choose.else > end", "a.out > end",
    )  # fmt: skip
    assert errors(value) == {}
    assert [i.code for i in warnings(value)] == ["MAYBE_MISSING"]


def test_parallel_nodes_that_always_run_give_no_warning() -> None:
    value = graph(
        {"start": MANUAL, "a": record(), "b": record(), "end": record(id=ref("a.record_id"))},
        "start.out > a", "start.out > b", "a.out > end", "b.out > end",
    )  # fmt: skip
    assert validate_graph(value) == []


class TestAiNeedsApproval:
    """AI output cannot leave the system before a person has approved exactly these values."""

    def test_a_direct_way_is_refused(self) -> None:
        value = graph(
            {
                "start": START,
                "read": READ,
                "extract": EXTRACT,
                "send": ("webhook.send", {"destination_id": DESTINATION, "data": {"done": True}}),
            },
            "start.out > read", "read.out > extract", "extract.out > send",
        )  # fmt: skip
        assert errors(value) == {"AI_WITHOUT_APPROVAL": ["extract", "send"]}

    def test_a_choice_that_depends_on_the_document_cannot_start_a_webhook(self) -> None:
        """No model and no value in the message, and still the document decides what is sent."""
        words = {"field": ref("read.text"), "operator": "contains", "value": "urgent"}
        urgent = {"name": "urgent", "label": "Urgent", "conditions": [words]}
        fixed = {"destination_id": DESTINATION, "data": {"pay": "now"}}
        value = graph(
            {
                "start": START, "read": READ, "choose": ("branch", {"cases": [urgent]}),
                "send": ("webhook.send", fixed),
            },
            "start.out > read", "read.out > choose", "choose.urgent > send",
        )  # fmt: skip
        assert set(errors(value)) == {"CONTENT_WITHOUT_APPROVAL"}

    def test_a_document_that_was_read_cannot_start_a_webhook(self) -> None:
        fixed = {"destination_id": DESTINATION, "data": {"read": True}}
        nodes = {"start": START, "read": READ, "send": ("webhook.send", fixed)}
        assert set(errors(graph(nodes, "start.out > read", "read.out > send"))) == {
            "CONTENT_WITHOUT_APPROVAL"
        }
        # Before the document is read, nothing of it can decide anything.
        assert errors(graph(nodes, "start.out > read", "start.out > send")) == {}

    @pytest.mark.parametrize("path", ["extract.total", "read.pages"])
    def test_an_unseen_value_cannot_choose_the_webhook_after_an_approval(self, path: str) -> None:
        """The approver saw one value. Another one must not decide which message is sent."""
        shown = {"fields": [{"key": "start", "label": "File", "value": ref("start.filename")}]}
        fixed = {"destination_id": DESTINATION, "data": {"pay": "now"}}
        value = graph(
            {
                "start": START, "read": READ, "extract": EXTRACT, "approve": ("approval", shown),
                "choose": branch(path), "send": ("webhook.send", fixed),
            },
            "start.out > read", "read.out > extract", "extract.out > approve",
            "approve.approved > choose", "choose.high > send",
        )  # fmt: skip
        assert errors(value) == {"UNSEEN_CHOICE": ["choose", "send"]}

    def test_an_approved_value_can_choose_the_webhook(self) -> None:
        nodes = {
            "start": START, "read": READ, "extract": EXTRACT, "approve": APPROVAL,
            "choose": branch("approve.values.total"), "send": WEBHOOK,
        }  # fmt: skip
        edges = ["start.out > read", "read.out > extract", "extract.out > approve",
                 "choose.high > send"]  # fmt: skip
        assert errors(graph(nodes, *edges, "approve.approved > choose")) == {}
        # After a rejection, the same value must not decide about a fixed message either.
        nodes["send"] = ("webhook.send", {"destination_id": DESTINATION, "data": {"pay": "now"}})
        assert set(errors(graph(nodes, *edges, "approve.rejected > choose"))) == {"REJECTED_CHOICE"}

    def test_a_way_around_the_approval_is_refused(self) -> None:
        nodes = {
            "start": START, "read": READ, "extract": EXTRACT,
            "choose": branch("extract.total"), "approve": APPROVAL, "send": WEBHOOK,
        }  # fmt: skip
        value = graph(
            nodes,
            "start.out > read", "read.out > extract", "extract.out > choose",
            "choose.high > approve", "approve.approved > send", "choose.else > send",
        )  # fmt: skip
        assert set(errors(value)) == {"AI_WITHOUT_APPROVAL"}

    def test_the_unresolved_port_is_no_way_around(self) -> None:
        value = invoice()
        value.edges.append(value.edges[0].model_copy(
            update={"source": "extract", "port": "unresolved", "target": "send"}
        ))  # fmt: skip
        assert set(errors(value)) == {"AI_WITHOUT_APPROVAL"}

    @pytest.mark.parametrize("path", ["extract.total", "read.text"])
    def test_the_webhook_cannot_send_a_value_that_was_not_shown(self, path: str) -> None:
        value = invoice()
        value.nodes[-1].config["data"] = {"total": ref(path)}  # type: ignore[assignment]
        assert set(errors(value)) == {"SENDS_UNSEEN_VALUE"}

    @pytest.mark.parametrize(
        "path", ["check.summary", "check.problems", "check.passed", "route.case"]
    )
    def test_a_result_that_repeats_a_value_of_the_model_cannot_be_sent(self, path: str) -> None:
        """A rule says "98765.43 is too high", and a branch reveals what the model chose."""
        rule = {"kind": "decimal_range", "field": ref("extract.total"), "maximum": 0}
        nodes = {
            "start": START, "read": READ, "extract": EXTRACT,
            "check": ("validate", {"rules": [rule]}),
            "route": branch("check.passed", 0), "approve": APPROVAL,
            "send": ("webhook.send", {"destination_id": DESTINATION, "data": {"note": ref(path)}}),
        }  # fmt: skip
        value = graph(
            nodes,
            "start.out > read", "read.out > extract", "extract.out > check", "check.valid > route",
            "check.invalid > route", "route.high > approve", "route.else > approve",
            "approve.approved > send",
        )  # fmt: skip
        assert set(errors(value)) == {"SENDS_UNSEEN_VALUE"}

    @pytest.mark.parametrize("path", ["check.summary", "route.case"])
    @pytest.mark.parametrize("also_approved", [True, False])
    def test_a_rule_that_looks_at_a_rejected_value_does_not_make_it_approved(
        self, path: str, also_approved: bool
    ) -> None:
        rule = {"kind": "decimal_range", "field": ref("approve.values.total"), "maximum": 0}
        nodes = {
            "start": START, "read": READ, "extract": EXTRACT, "approve": APPROVAL,
            "check": ("validate", {"rules": [rule]}), "route": branch("check.passed", 0),
            "send": ("webhook.send", {"destination_id": DESTINATION, "data": {"note": ref(path)}}),
        }  # fmt: skip
        edges = [
            "start.out > read", "read.out > extract", "extract.out > approve",
            "check.valid > route", "check.invalid > route",
            "route.high > send", "route.else > send",
        ]  # fmt: skip
        after_no = "approve.rejected > check"
        after_yes = "approve.approved > check"
        value = graph(nodes, *edges, after_no, *([after_yes] if also_approved else []))
        assert set(errors(value)) == {"SENDS_REJECTED_VALUE"}
        assert errors(graph(nodes, *edges, after_yes)) == {}

    def test_a_check_of_the_start_values_can_be_sent(self) -> None:
        rule = {"kind": "decimal_range", "field": ref("start.amount"), "maximum": 0}
        value = graph(
            {
                "start": MANUAL,
                "check": ("validate", {"rules": [rule]}),
                "send": (
                    "webhook.send",
                    {"destination_id": DESTINATION, "data": {"note": ref("check.summary")}},
                ),
            },
            "start.out > check", "check.valid > send", "check.invalid > send",
        )  # fmt: skip
        assert errors(value) == {}

    @pytest.mark.parametrize("other", [record(), APPROVAL], ids=["a step", "another approval"])
    def test_another_way_to_the_webhook_would_ignore_a_rejection(
        self, other: tuple[str, dict[str, object]]
    ) -> None:
        """One live connection starts a step, so the webhook would run after "rejected"."""
        value = graph(
            {"start": START, "read": READ, "extract": EXTRACT, "approve": APPROVAL, "other": other,
             "send": WEBHOOK},
            "start.out > read", "read.out > extract", "extract.out > approve",
            "approve.approved > send",
            "extract.out > other" if other[0] == "approval" else "start.out > other",
            f"other.{'approved' if other[0] == 'approval' else 'out'} > send",
        )  # fmt: skip
        assert set(errors(value)) == {"SENDS_REJECTED_VALUE"}

    def test_rejected_values_cannot_be_sent(self) -> None:
        value = invoice()
        value.edges[-1].port = "rejected"
        assert set(errors(value)) == {"SENDS_REJECTED_VALUE"}

    def test_a_rejection_itself_can_be_reported(self) -> None:
        value = invoice()
        value.edges[-1].port = "rejected"
        value.nodes[-1].config["data"] = {"decision": ref("approve.decision")}  # type: ignore[assignment]
        assert errors(value) == {}

    def test_a_webhook_without_ai_needs_no_approval(self) -> None:
        value = graph(
            {
                "start": MANUAL,
                "send": (
                    "webhook.send",
                    {"destination_id": DESTINATION, "data": {"amount": ref("start.amount")}},
                ),
            },
            "start.out > send",
        )
        assert errors(value) == {}


def test_size_limits() -> None:
    nodes = {"start": MANUAL} | {f"n{i}": record() for i in range(50)}
    value = graph(nodes, *(f"start.out > n{i}" for i in range(50)))
    assert set(errors(value)) == {"TOO_MANY_NODES"}
