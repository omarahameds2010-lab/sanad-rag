export type ChunkerType = 'arabic' | 'baseline' | 'hierarchical' | 'structured';
export type QuestionType = 'ESSAY' | 'SHORT_ANSWER';
export type EvidenceType = 'SUPPORTED' | 'PARTIAL' | 'ABSENT';

export interface HealthResponse {
  status: string;
  qdrant_ok: boolean;
  db_ok: boolean;
}

export interface IngestResponse {
  source_id: string;
  n_chunks: number;
  embedding_model: string;
  chunker_type: string;
  n_parents?: number | null;
  n_children?: number | null;
}

export interface QueryResponse {
  answer: string;
  cited_chunk_ids: string[];
  retrieval_ms: number;
  generation_ms: number;
  reranker_used: string;
  query_expansion_enabled?: boolean;
  branch?: string | null;
  source_ids?: string[] | null;
  learned_memory_ids?: string[];
}

export interface ExtractivePassage {
  chunk_id: string;
  source_id: string;
  branch: string;
  text: string;
  score: number;
}

export interface ExtractiveResponse {
  passages: ExtractivePassage[];
  cited_chunk_ids: string[];
  retrieval_ms: number;
  reranker_used: string;
  chunker_type: string;
  query_expansion_enabled: boolean;
  branch?: string | null;
  source_ids?: string[] | null;
  learned_passages?: ExtractivePassage[];
}

export interface RubricCriterion {
  id: string;
  description: string;
  max_score: number;
}

export interface CriterionResult {
  criterion_id: string;
  earned: number;
  max: number;
  evidence: string | null;
  evidence_type: EvidenceType;
  feedback_ar: string;
}

export interface EvaluationResponse {
  evaluation_id: string;
  request_id: string;
  status: 'COMPLETED' | 'FAILED';
  suggested_score: number;
  max_score: number;
  criteria: CriterionResult[];
  feedback_ar: string;
  review_signal: number;
  needs_teacher_review: boolean;
  knowledge_gaps: string[];
  provenance: Record<string, unknown>;
  usage: Record<string, unknown>;
}

export interface EvaluateRunResponse {
  run_id: string;
  n_examples: number;
  status: string;
}

export interface EvaluateReport {
  run_id: string;
  config_name: string;
  started_at?: string;
  n_examples: number;
  precision_at_k: number | null;
  recall_at_k: number | null;
  p50_latency_seconds: number | null;
  p95_latency_seconds: number | null;
}

export interface ApiError {
  status: number;
  code: string;
  message: string;
  retryable: boolean;
}

export interface LearnedMemory {
  memory_id: string;
  kind: string;
  question?: string | null;
  content: string;
  source?: string | null;
  branch?: string | null;
  tags: string[];
  status: string;
  use_count: number;
  created_at?: string | null;
  updated_at?: string | null;
  duplicate?: boolean;
}

export interface MemoryListResponse {
  items: LearnedMemory[];
  total: number;
  limit: number;
  offset: number;
}

export interface LearningStats {
  total_memories: number;
  by_kind: Record<string, number>;
  by_branch: Record<string, number>;
  feedback_entries: number;
  total_recalls: number;
}

export interface FeedbackEntry {
  feedback_id: string;
  question: string;
  answer?: string | null;
  rating: number;
  correction?: string | null;
  memory_id?: string | null;
  created_at: string;
}

export interface FeedbackListResponse {
  items: FeedbackEntry[];
}

export type ChatUserRole = 'student' | 'teacher';

export interface ChatRequest {
  question: string;
  tenant_id?: string;
  user_id?: string;
  user_role?: ChatUserRole;
  top_k?: number;
  branch?: string;
  source_ids?: string[];
  use_learned_memory?: boolean;
}

export interface ChatResponse {
  answer: string;
  cited_chunk_ids: string[];
  learned_memory_ids: string[];
  model_used: string;
  retrieval_ms: number;
  generation_ms: number;
  citations_repaired?: boolean;
  unknown_cited_ids?: string[];
}
