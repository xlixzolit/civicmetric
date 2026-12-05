"""civicmetric: Open-source mathematical toolkit for public fiscal & governance auditing."""

from .adapters import DJPKBudgetLine, djpk_lines_to_transactions, load_djpk_apbd, load_ocds_releases
from .background import evaluate_background
from .composite import (
    DEFAULT_WEIGHTS,
    CompositeAuditResult,
    compute_composite_index,
    weight_sensitivity_analysis,
)
from .fiscal import (
    BENFORD_EXPECTED,
    BENFORD_SECOND_EXPECTED,
    INDONESIA_LEGAL_THRESHOLDS,
    benford_first_digit_test,
    benford_second_digit_test,
    detect_amount_outliers,
    detect_threshold_bunching,
    evaluate_fiscal_audit,
    last_two_digits_rounding_test,
    vendor_concentration_hhi,
    year_end_spending_spike,
)
from .network import (
    analyze_bipartite_procurement_graph,
    brandes_betweenness_centrality,
    build_adjacency,
    detect_communities_label_propagation,
    detect_conflict_triangles,
    evaluate_network_risk,
    shortest_path_distance,
    weighted_risk_distance,
)
from .policy import difference_in_differences, evaluate_policies, score_policy_program
from .report import to_json, to_markdown
from .schemas import (
    BackgroundSignal,
    EducationRecord,
    FiscalTransaction,
    ModuleScore,
    OfficialProfile,
    PolicyProgram,
    RelationEdge,
    WealthRecord,
    WealthSnapshot,
    parse_currency,
)
from .technocracy import evaluate_technocracy, score_education_quality, score_official_technocracy
from .wealth import compute_cagr, compute_unexplained_inflow, evaluate_wealth_delta

__version__ = "0.2.1"

__all__ = [
    "__version__",
    "BENFORD_EXPECTED",
    "BENFORD_SECOND_EXPECTED",
    "DEFAULT_WEIGHTS",
    "DJPKBudgetLine",
    "INDONESIA_LEGAL_THRESHOLDS",
    "BackgroundSignal",
    "CompositeAuditResult",
    "EducationRecord",
    "FiscalTransaction",
    "ModuleScore",
    "OfficialProfile",
    "PolicyProgram",
    "RelationEdge",
    "WealthRecord",
    "WealthSnapshot",
    "analyze_bipartite_procurement_graph",
    "benford_first_digit_test",
    "benford_second_digit_test",
    "brandes_betweenness_centrality",
    "build_adjacency",
    "compute_cagr",
    "compute_composite_index",
    "compute_unexplained_inflow",
    "detect_amount_outliers",
    "detect_communities_label_propagation",
    "detect_conflict_triangles",
    "detect_threshold_bunching",
    "difference_in_differences",
    "djpk_lines_to_transactions",
    "evaluate_background",
    "evaluate_fiscal_audit",
    "evaluate_network_risk",
    "evaluate_policies",
    "evaluate_technocracy",
    "evaluate_wealth_delta",
    "last_two_digits_rounding_test",
    "load_djpk_apbd",
    "load_ocds_releases",
    "parse_currency",
    "score_education_quality",
    "score_official_technocracy",
    "score_policy_program",
    "shortest_path_distance",
    "to_json",
    "to_markdown",
    "vendor_concentration_hhi",
    "weight_sensitivity_analysis",
    "weighted_risk_distance",
    "year_end_spending_spike",
]
