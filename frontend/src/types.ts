export interface Pattern {
  code: string;
  label: string;
}

export interface PatternCount extends Pattern {
  count: number;
}

export interface CompaniesSnapshot {
  status: string;
  namespace: string;
  run_id: string;
  document_count: number;
  capture_count: number;
}

export interface SnapshotRef {
  namespace: string;
  run_id: string;
}

export interface Company {
  name: string;
  dart_corp_code: string;
  stock_code: string | null;
  default_as_of: string;
  default_question: string | null;
  case_id: string | null;
}

export interface CompaniesResponse {
  snapshot: CompaniesSnapshot;
  companies: Company[];
}

export interface WorkspaceDocument {
  document_id: string;
  title: string;
  published_at: string;
  source_url: string;
  patterns: Pattern[];
  evidence_ids: string[];
}

export type PathKind = "risk" | "provenance";

export interface Relation {
  from: string;
  kind: string;
  to: string;
  path_kind: PathKind;
  stance: string;
  evidence_id: string;
  document_id: string;
  published_at: string;
}

export interface Evidence {
  evidence_id: string;
  document_id: string;
  title: string;
  published_at: string;
  source_url: string;
  location: string;
  quote: string;
  // 인용문에서 표의 행이 시작하는 자리입니다. 표가 없으면 오지 않습니다.
  line_starts?: number[];
  // 인용한 행이 있는 표의 제목, 열 이름과 항목 이름 중 인용문에 들어 있지 않은 것입니다.
  names_above?: string[];
  page?: number | null;
  source_sha256?: string | null;
  source_span?: [number, number] | null;
  stance?: string | null;
}

export interface Coverage {
  status: "ok" | "no_evidence" | string;
  document_count: number;
  evidence_count: number;
  relation_count: number;
  risk_relation_count: number;
}

export interface WorkspaceResponse {
  company: string;
  as_of: string;
  snapshot: SnapshotRef;
  coverage: Coverage;
  documents: WorkspaceDocument[];
  relations: Relation[];
  evidence: Record<string, Evidence>;
  notices: string[];
}

export interface ScreenerDocument {
  document_id: string;
  title: string;
  published_at: string;
  source_url: string;
}

export interface ScreenerMatch extends PatternCount {
  latest_published_at: string;
  documents: ScreenerDocument[];
}

export interface ScreenerRow {
  company: string;
  dart_corp_code: string;
  matched_count: number;
  latest_matched_at: string | null;
  document_count: number;
  matched: ScreenerMatch[];
  workspace?: boolean;
  market?: string | null;
  stock_code?: string | null;
}

export type ScreenerScope = "verified" | "market";

export interface ScreenerIndex {
  source: string;
  period_start: string;
  period_end: string;
  markets: string[];
  disclosure_types: string[];
  row_count: number;
  fetched_at: string;
  complete: boolean;
}

export interface ScreenerResponse {
  as_of: string;
  scope?: ScreenerScope;
  snapshot: SnapshotRef;
  universe: {
    company_count: number;
    document_count: number;
    first_published_at: string | null;
    last_published_at: string | null;
    index?: ScreenerIndex | null;
  };
  patterns: (Pattern & { description: string })[];
  selected: string[];
  min_matches: number;
  total_rows?: number;
  row_limit?: number;
  notices?: string[];
  rows: ScreenerRow[];
  insufficient: { company: string; dart_corp_code: string; reason: string }[];
  disclaimer: string;
}

export interface CaseItem {
  case_id: string;
  company: string;
  related_companies: string[];
  stock_code: string;
  risk_type: string;
  summary: string;
  relation_chain: string[];
  question: string;
  benchmark_as_of: string;
  source_title: string;
  source_url: string;
  document_count: number;
  patterns: PatternCount[];
}

export interface CasesResponse {
  cases: CaseItem[];
  notice: string;
}

export interface LineageEdge {
  from: string;
  kind: string;
  to: string;
  evidence_id: string;
  document_id: string;
  published_at: string;
  location?: string;
  source_url?: string;
  source_sha256?: string;
  source_span?: [number, number];
}

export interface AnalysisCard {
  title: string;
  path_kind: PathKind;
  summary: string;
  graph_path?: { entities: string[]; relations: string[]; lineage?: LineageEdge[] };
  citations?: Evidence[];
  mitigations?: Evidence[];
  uncertainty?: string | null;
  risk_trigger?: string | null;
  potential_impact?: string | null;
}

export interface ModelCall {
  requested_model?: string | null;
  response_model?: string | null;
  http_status?: number | null;
  elapsed_ms?: number | null;
}

export interface Receipt {
  execution?: { id?: string; started_at?: string };
  coverage?: {
    autorag?: { status?: string; methods?: string[]; call?: { elapsed_ms?: number | null } | null };
    openai?: { status?: string; call?: ModelCall | null };
    qwen?: {
      status?: string;
      call?: ModelCall | null;
      verified_excerpt?: { evidence_id: string; quote: string } | null;
    };
  };
  [key: string]: unknown;
}

export interface AskRequest {
  company: string;
  as_of: string;
  question: string;
}

// 담보 주식의 합계를 물었을 때만 옵니다. 값은 저장한 공시 표에서 읽고 모델은 쓰지 않습니다.
export type PledgedTotal =
  | {
      status: "answered";
      value: string;
      row_sum: string | null;
      contracts: number;
      decision: "supported" | "qualified";
      holder: string;
      document_id: string;
      title: string;
      published_at: string;
      source_url: string;
    }
  | { status: "undecided" | "not_stored" | "not_connected" }
  | { status: "not_collected"; until: string };

// 질문에 대해 고른 인용문입니다. later_days는 인용문에 적힌 날짜 중 기준일보다 뒤의 날짜입니다.
export interface ChosenQuote extends Evidence {
  later_days: string[];
}

export interface AskResponse {
  company: string;
  as_of: string;
  // 로컬 API만 돌려줍니다. 공개 응답에는 없어서 화면은 제출한 질문을 씁니다.
  question?: string;
  display: "cards" | "withheld";
  withheld_reason: string | null;
  // question과 같이 로컬 API만 돌려줍니다.
  pledged_total?: PledgedTotal | null;
  // 질문의 말을 공시에서 쓰는 이름으로 바꿔 검색에 더한 것입니다.
  filing_words?: string[];
  selected?: ChosenQuote[];
  // 모델이 고르기 전에 질문과 가까운 순서로 추린 원문입니다.
  closest?: ChosenQuote[];
  cards: AnalysisCard[];
  warnings: string[];
  summary: {
    eligible: number;
    candidate_document_count: number;
    graph_status: string;
    graph_path_count: number;
    autorag_status: string;
    autorag_methods: string[];
    openai_status: string;
    qwen_status: string;
  };
  receipt: Receipt;
}

// 사실 DB는 선택 사항입니다. 연결하지 않으면 목록과 결과 대신 not_connected가 옵니다.
export interface FactCompaniesResponse {
  status: "ready" | "not_connected";
  // name은 가장 최근 공시의 이름이고, names는 저장한 공시에 적힌 모든 이름입니다.
  companies: { name: string; names: string[]; documents: number; first_day: string; last_day: string }[];
}

export interface FactItem {
  form: string;
  item: string | null;
  row: string | null;
  column: string | null;
  // 찾은 값의 수입니다. values에는 최근 것부터 몇 개만 담습니다.
  count: number;
  values: {
    value: string;
    company: string;
    published_at: string;
    title: string;
    source_url: string;
    held: boolean;
    note: string | null;
    // 적재할 때 AI 모델이 이름 칸을 가리킨 값입니다. 값은 어느 경우에도 모델이 쓰지 않습니다.
    named_by_model: boolean;
  }[];
}

export interface FactsResponse {
  status: "ready" | "not_connected";
  company: string;
  as_of: string;
  question: string;
  pledged_total: PledgedTotal | null;
  items: FactItem[];
  /** False when only letters were compared: no vectors are stored for the names, or the local model is missing. */
  by_meaning: boolean;
}

export type TabKey = "explore" | "numbers" | "screener" | "cases";

export type Selection =
  | { type: "document"; documentId: string }
  | { type: "evidence"; evidenceId: string }
  | null;
