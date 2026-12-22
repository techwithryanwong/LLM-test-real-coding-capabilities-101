export interface ChainEvent {
  id: string;
  ts: string;
  service: string;
  event: string;
}

export interface Report {
  incident_request_id: string;
  terminal_status: number;
  blocking_transaction: string;
  failed_transaction: string;
  root_cause: string;
  causal_chain: ChainEvent[];
}

export interface LogLine {
  id: string;
  ts: string;
  service: string;
  level: string;
  msg: string;
  request_id?: string;
  tx?: string;
  blocker_tx?: string;
  status?: number;
  [key: string]: unknown;
}
