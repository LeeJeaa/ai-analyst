import type {
  AnalysisResult,
  AnalysisSseEvent,
  AnalysisSubmitRequest,
  CritiqueIssue,
  CritiqueReport,
} from "@/types/apiTypes";

export interface MockAnalysisTimedEvent {
  delayMs: number;
  event: AnalysisSseEvent;
}

const mockStartTime = Date.parse("2026-04-05T15:30:00+08:00");
const commonIssues: CritiqueIssue[] = [
  {
    id: "critique-001",
    question: "是否充分说明了在线数据与离线数据的边界？",
    severity: "medium",
    suggestion: "在结果页增加数据来源标签，避免用户误解。",
  },
  {
    id: "critique-002",
    question: "是否展示了可能影响判断的外部风险因素？",
    severity: "low",
    suggestion: "在结论区补充宏观与政策变化的提醒。",
  },
];

function toIso(offsetSeconds: number) {
  return new Date(mockStartTime + offsetSeconds * 1000).toISOString();
}

function buildCritiqueReport(): CritiqueReport {
  return {
    overall_quality_score: 0.82,
    total_critical_issues: 0,
    total_high_issues: 1,
    agent_critiques: {
      JudgeAgent: {
        score: 0.8,
        issues: 2,
        critical: 0,
        high: 1,
        dimension_scores: [
          {
            dimension: "数据来源可靠性",
            score: 0.84,
            weight: 0.25,
            issues: [commonIssues[0]],
          },
          {
            dimension: "逻辑完整性",
            score: 0.78,
            weight: 0.25,
            issues: [commonIssues[1]],
          },
        ],
      },
    },
    improvement_suggestions: ["补充关键假设说明", "在结果页中加入宏观风险提醒"],
    recommendations: ["保留 Critique 面板", "为裁决结果增加证据链接入口"],
  };
}

function buildCompleteResult(request: AnalysisSubmitRequest, companyName: string): AnalysisResult {
  const critiqueEnabled = request.enable_critique ?? true;

  return {
    task_id: "mock_task_20260405_001",
    status: "completed",
    query: request.query,
    company_codes: request.company_codes,
    user_type: request.user_type,
    final_conclusion: `${companyName} 当前呈现稳健增长趋势，建议继续跟踪经营质量与行业节奏。`,
    confidence_score: 0.78,
    quality_score: critiqueEnabled ? 0.82 : undefined,
    critique_report: critiqueEnabled ? buildCritiqueReport() : undefined,
    created_at: toIso(0),
    completed_at: critiqueEnabled ? toIso(12) : toIso(9),
    execution_time_ms: critiqueEnabled ? 12000 : 9000,
  };
}

export function createMockAnalysisSseTimeline(
  request: AnalysisSubmitRequest,
  companyName: string,
): MockAnalysisTimedEvent[] {
  const critiqueEnabled = request.enable_critique ?? true;
  const result = buildCompleteResult(request, companyName);

  const timeline: MockAnalysisTimedEvent[] = [
    {
      delayMs: 500,
      event: {
        event: "agent_start",
        data: { agent: "FinancialAgent", timestamp: toIso(0) },
      },
    },
    {
      delayMs: 800,
      event: {
        event: "agent_complete",
        data: {
          agent: "FinancialAgent",
          output: {
            summary: `${companyName} 的营收与盈利指标保持正向，现金流表现稳定。`,
            highlight: "财务面信号整体偏正面。",
          },
          timestamp: toIso(2),
        },
      },
    },
    {
      delayMs: 500,
      event: {
        event: "agent_start",
        data: { agent: "ResearchAgent", timestamp: toIso(3) },
      },
    },
    {
      delayMs: 800,
      event: {
        event: "agent_complete",
        data: {
          agent: "ResearchAgent",
          output: {
            summary: `${companyName} 的研报观点以成长预期和行业份额为主线。`,
            highlight: "研究面强化了成长叙事。",
          },
          timestamp: toIso(5),
        },
      },
    },
    {
      delayMs: 500,
      event: {
        event: "agent_start",
        data: { agent: "MacroAgent", timestamp: toIso(6) },
      },
    },
    {
      delayMs: 800,
      event: {
        event: "agent_complete",
        data: {
          agent: "MacroAgent",
          output: {
            summary: "产业政策和新能源链条景气度仍然是关键外部变量。",
            highlight: "宏观与行业环境提供外部支撑。",
          },
          timestamp: toIso(8),
        },
      },
    },
    {
      delayMs: 500,
      event: {
        event: "agent_start",
        data: { agent: "JudgeAgent", timestamp: toIso(9) },
      },
    },
    {
      delayMs: 700,
      event: {
        event: "agent_complete",
        data: {
          agent: "JudgeAgent",
          output: {
            summary: `${companyName} 当前结论偏正面，但仍需关注外部风险和节奏变化。`,
            conclusion: "继续跟踪",
          },
          timestamp: toIso(10),
        },
      },
    },
  ];

  if (critiqueEnabled) {
    timeline.push(
      {
        delayMs: 450,
        event: {
          event: "critique_start",
          data: { round: 1, timestamp: toIso(11) },
        },
      },
      {
        delayMs: 700,
        event: {
          event: "critique_findings",
          data: {
            findings: [
              {
                dimension: "数据来源可靠性",
                score: 0.84,
                weight: 0.25,
                issues: [commonIssues[0]],
              },
              {
                dimension: "逻辑完整性",
                score: 0.78,
                weight: 0.25,
                issues: [commonIssues[1]],
              },
              {
                dimension: "时效性",
                score: 0.86,
                weight: 0.2,
                issues: [],
              },
            ],
            timestamp: toIso(12),
          },
        },
      },
      {
        delayMs: 550,
        event: {
          event: "quality_report",
          data: {
            score: 0.82,
            issues: 2,
            timestamp: toIso(13),
          },
        },
      },
    );
  }

  timeline.push({
    delayMs: 650,
    event: {
      event: "complete",
      data: {
        result,
        timestamp: critiqueEnabled ? toIso(14) : toIso(11),
      },
    },
  });

  return timeline;
}
