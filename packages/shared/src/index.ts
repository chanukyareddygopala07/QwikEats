/**
 * QwikEats shared TypeScript contract types.
 *
 * These are hand-maintained minimal contracts for the M0.3 foundation.
 * They mirror the FastAPI/Pydantic response shapes described in
 * docs/M0.2_API_AND_DATABASE_DESIGN.md.
 *
 * Future work: regenerate or synchronize these types from the FastAPI
 * OpenAPI schema (see docs/M0.3_FOUNDATION_REPORT.md).
 */

// ---------------------------------------------------------------------------
// API response envelope
// ---------------------------------------------------------------------------

/** Successful API response: `{"success": true, "data": ...}`. */
export type ApiSuccess<T> = {
  success: true;
  data: T;
};

/** Error response: `{"success": false, "error": ...}`. */
export type ApiError = {
  success: false;
  error: {
    code: string;
    message: string;
  };
};

/** Union of all possible API responses. */
export type ApiResponse<T> = ApiSuccess<T> | ApiError;

// ---------------------------------------------------------------------------
// Domain status types (mirror the Python enums in the backend).
// Initial order status is "PLACED" (M0.5 decision D-2, approved 2026-12-23);
// order status and payment status are separate enums.
// Status-separation correction (2026-12-23): refund states live ONLY in
// PaymentStatus — refund processing never changes OrderStatus (a cancelled
// order stays CANCELLED; a refund request sets payment_status=REFUND_PENDING;
// a successful partial refund -> PARTIALLY_REFUNDED; a successful full refund
// -> REFUNDED).
// ---------------------------------------------------------------------------

export type OrderStatus =
  | "PLACED"
  | "ACCEPTED"
  | "PREPARING"
  | "READY"
  | "COLLECTED"
  | "CANCELLED";

export type PaymentStatus =
  | "UNPAID"
  | "PAID"
  | "FAILED"
  | "REFUND_PENDING"
  | "PARTIALLY_REFUNDED"
  | "REFUNDED";

export type UserRole = "student" | "staff" | "admin";

export const ORDER_STATUSES: readonly OrderStatus[] = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "READY",
  "COLLECTED",
  "CANCELLED",
];

export const PAYMENT_STATUSES: readonly PaymentStatus[] = [
  "UNPAID",
  "PAID",
  "FAILED",
  "REFUND_PENDING",
  "PARTIALLY_REFUNDED",
  "REFUNDED",
];

// Compile-time guard: OrderStatus and PaymentStatus must stay disjoint.
// If any value appears in both unions, `npm run typecheck` (CI) fails.
type Assert<T extends true> = T;
export type OrderPaymentStatusDisjoint = Assert<
  [Extract<OrderStatus, PaymentStatus>] extends [never] ? true : false
>;

export const USER_ROLES: readonly UserRole[] = ["student", "staff", "admin"];

// ---------------------------------------------------------------------------
// Health endpoint contracts
// ---------------------------------------------------------------------------

export interface HealthResponse {
  status: "healthy";
  service: string;
  version: string;
}

export type ReadinessStatus = "ready" | "unavailable";

export type ReadinessDatabase = "connected" | "not_configured" | "unreachable";

export interface ReadinessResponse {
  status: ReadinessStatus;
  database: ReadinessDatabase;
  detail?: string;
}

// ---------------------------------------------------------------------------
// Application constants
// ---------------------------------------------------------------------------

export const API_VERSION = "v1";
export const API_BASE_PATH = "/api/v1";
export const SERVICE_NAME = "qwikeats-api";
export const SERVICE_VERSION = "0.1.0";
export const APP_ENV = "development";
export const LOG_LEVEL = "INFO";

// ---------------------------------------------------------------------------
// Placeholder contracts for future shared validation types
// ---------------------------------------------------------------------------

export type OrderId = string;
export type PickupNumber = string;

export interface OrderSummary {
  id: OrderId;
  pickup_number: PickupNumber;
  status: OrderStatus;
  total_paise: number;
  created_at: string;
}
