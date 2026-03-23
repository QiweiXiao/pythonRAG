"""Core analysis modules for building the knowledge graph."""

from pythonrag.core.analysis.call_analyzer import (
    CallAnalyzer,
    CallRelation,
    CallAnalysisResult,
)
from pythonrag.core.analysis.heritage_analyzer import (
    HeritageAnalyzer,
    HeritageRelation,
    HeritageAnalysisResult,
    HeritageType,
)
from pythonrag.core.analysis.import_analyzer import (
    ImportAnalyzer,
    ImportRelation,
    ImportAnalysisResult,
)
from pythonrag.core.analysis.graph_builder import GraphBuilder, BuildResult
from pythonrag.core.analysis.pipeline import (
    AnalysisPipeline,
    PipelineResult,
    FileAnalysisResult,
)
from pythonrag.core.analysis.community_detector import (
    CommunityDetector,
    Community,
    CommunityDetectionResult,
)
from pythonrag.core.analysis.flow_tracer import (
    FlowTracer,
    FlowStep,
    ExecutionFlow,
    EntryPoint,
)
from pythonrag.core.analysis.incremental_updater import (
    IncrementalUpdater,
    IncrementalUpdateResult,
    FileChange,
)
from pythonrag.core.analysis.impact_analyzer import (
    ImpactAnalyzer,
    ImpactReport,
)

__all__ = [
    "CallAnalyzer",
    "CallRelation",
    "CallAnalysisResult",
    "HeritageAnalyzer",
    "HeritageRelation",
    "HeritageAnalysisResult",
    "HeritageType",
    "ImportAnalyzer",
    "ImportRelation",
    "ImportAnalysisResult",
    "GraphBuilder",
    "BuildResult",
    "AnalysisPipeline",
    "PipelineResult",
    "FileAnalysisResult",
    "CommunityDetector",
    "Community",
    "CommunityDetectionResult",
    "FlowTracer",
    "FlowStep",
    "ExecutionFlow",
    "EntryPoint",
    "IncrementalUpdater",
    "IncrementalUpdateResult",
    "FileChange",
    "ImpactAnalyzer",
    "ImpactReport",
]
