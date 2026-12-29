// 2026-10-08 (Payments Phase 1): fee setup, business details, centres,
// document numbering and the change history. Admin only.
import { api } from "@/lib/api";

export type BillingType = "MONTHLY" | "ONE_TIME";

export type FeeItem = {
  feeItemId: string;
  name: string;
  description: string | null;
  amountPaise: number;
  amount: string;
  amountDisplay: string;
  gstIncluded: boolean;
  gstRatePercent: number;
  taxableDisplay: string;
  gstDisplay: string;
  billingType: BillingType;
  billingTypeLabel: string;
  displayOrder: number;
  isActive: boolean;
  legacyNames: string[];
  updatedAt: string | null;
};

export type BusinessProfile = {
  legalName: string;
  brandName: string | null;
  gstin: string | null;
  pan: string | null;
  registeredAddress: string | null;
  email: string | null;
  phone: string | null;
  logoUrl: string | null;
  invoiceFooter: string | null;
  // 2026-12-02: the UPI ID and bank account on unpaid invoices.
  payDetailsEnabled: boolean;
  upiId: string | null;
  bankAccountName: string | null;
  bankAccountNumber: string | null;
  bankIfsc: string | null;
  bankBranch: string | null;
  updatedAt: string | null;
};

export type PaymentCentre = {
  centreId: string;
  code: string;
  name: string;
  address: string | null;
  phone: string | null;
  displayOrder: number;
  isActive: boolean;
  studentCount: number;
};

export type NumberSequence = {
  key: "INVOICE" | "RECEIPT";
  label: string;
  prefix: string;
  padWidth: number;
  isConfigured: boolean;
  nextNumber: number;
  nextFormatted: string;
  lastIssuedNumber: number | null;
  lastIssuedFormatted: string | null;
  // 2026-11-27: the highest number any document carries, issued here or
  // carried over from the old platform.
  highestUsedNumber?: number | null;
  highestUsedFormatted?: string | null;
};

export type PaymentSettings = {
  business: BusinessProfile;
  // A ₹1 UPI QR (a data: URI) to scan and check the UPI ID; null without one.
  payDetailsPreviewQr: string | null;
  centres: PaymentCentre[];
  numbering: NumberSequence[];
  activeStudentsWithoutCentre: number;
};

export type CentreStudent = {
  studentId: string;
  studentName: string;
  studentCode: string;
  customId: string | null;
  levelCode: string | null;
  moduleCode: string | null;
  teacherName: string | null;
  isActive: boolean;
  centreId: string | null;
  centreName: string | null;
};

export type PaymentAuditEntry = {
  id: string;
  entityType: string;
  entityId: string;
  action: string;
  actorName: string | null;
  reason: string | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  createdAt: string | null;
};

export async function listFeeItems(): Promise<FeeItem[]> {
  const { data } = await api.get<{ feeItems: FeeItem[] }>("/admin/payments/fee-items");
  return data.feeItems;
}

export async function createFeeItem(payload: { name: string; amount: string; gstIncluded: boolean; billingType: BillingType; description?: string | null }): Promise<FeeItem> {
  const { data } = await api.post<FeeItem>("/admin/payments/fee-items", payload);
  return data;
}

export async function updateFeeItem(
  feeItemId: string,
  payload: { name?: string; amount?: string; gstIncluded?: boolean; billingType?: BillingType; description?: string | null; clearDescription?: boolean; reason?: string | null }
): Promise<FeeItem> {
  const { data } = await api.patch<FeeItem>(`/admin/payments/fee-items/${feeItemId}`, payload);
  return data;
}

export async function setFeeItemActive(feeItemId: string, payload: { isActive: boolean; reason?: string | null }): Promise<FeeItem> {
  const { data } = await api.post<FeeItem>(`/admin/payments/fee-items/${feeItemId}/active`, payload);
  return data;
}

export async function reorderFeeItems(orderedIds: string[]): Promise<FeeItem[]> {
  const { data } = await api.post<{ feeItems: FeeItem[] }>("/admin/payments/fee-items/reorder", { orderedIds });
  return data.feeItems;
}

export async function getPaymentSettings(): Promise<PaymentSettings> {
  const { data } = await api.get<PaymentSettings>("/admin/payments/settings");
  return data;
}

export async function updateBusinessProfile(payload: Partial<Omit<BusinessProfile, "updatedAt">>): Promise<BusinessProfile> {
  const { data } = await api.put<BusinessProfile>("/admin/payments/settings/business", payload);
  return data;
}

export async function createCentre(payload: { name: string; address?: string | null; phone?: string | null }): Promise<PaymentCentre> {
  const { data } = await api.post<PaymentCentre>("/admin/payments/centres", payload);
  return data;
}

export async function updateCentre(centreId: string, payload: { name?: string; address?: string | null; phone?: string | null; isActive?: boolean; reason?: string | null }): Promise<PaymentCentre> {
  const { data } = await api.patch<PaymentCentre>(`/admin/payments/centres/${centreId}`, payload);
  return data;
}

export async function listCentreStudents(): Promise<CentreStudent[]> {
  const { data } = await api.get<{ students: CentreStudent[] }>("/admin/payments/centres/students");
  return data.students;
}

export async function assignStudentsToCentre(payload: { studentIds: string[]; centreId: string | null }): Promise<{ studentsSelected: number; studentsChanged: number; centreName: string | null }> {
  const { data } = await api.post("/admin/payments/centres/assign", payload);
  return data;
}

export async function setStartingNumber(sequenceKey: "INVOICE" | "RECEIPT", payload: { nextNumber: number; reason?: string | null; allowGap?: boolean }): Promise<NumberSequence> {
  const { data } = await api.put<NumberSequence>(`/admin/payments/numbering/${sequenceKey}`, payload);
  return data;
}

export async function listPaymentAudit(params: { entityType?: string; entityId?: string; limit?: number }): Promise<PaymentAuditEntry[]> {
  const { data } = await api.get<{ entries: PaymentAuditEntry[] }>("/admin/payments/audit", { params });
  return data.entries;
}

// ---------------------------------------------------------------------------
// 2026-10-08 (Payments Phase 2): invoices.
// ---------------------------------------------------------------------------

export type InvoiceStatus = "PENDING" | "PART_PAID" | "PAID" | "CANCELLED";

export type InvoiceRunRequest = {
  feeItemIds: string[];
  studentIds: string[];
  billingMonth?: number | null;
  billingYear?: number | null;
  invoiceDate?: string | null;
  dueDate?: string | null;
  allowRepeatOneTime?: boolean;
};

export type InvoicePlanLine = {
  studentId: string;
  studentName: string;
  studentCode: string;
  feeItemId: string;
  feeName: string;
  periodLabel: string | null;
  amountPaise: number;
  amountDisplay: string;
  reason?: string;
  advancePaise?: number;
  advanceDisplay?: string | null;
};

export type InvoicePreview = {
  advanceAppliedPaise: number;
  advanceAppliedDisplay: string;
  advanceStudents: number;
  numberingReady: boolean;
  nextNumber: string | null;
  invoiceDate: string;
  dueDate: string;
  periodLabel: string | null;
  studentsSelected: number;
  studentsInvoiced: number;
  invoiceCount: number;
  skippedCount: number;
  totalPaise: number;
  totalDisplay: string;
  invoices: InvoicePlanLine[];
  skipped: InvoicePlanLine[];
};

export type InvoiceBatchResult = {
  batchId: string;
  replayed: boolean;
  invoiceCount: number;
  skippedCount: number;
  totalPaise: number;
  totalDisplay: string;
  firstNumber: string | null;
  lastNumber: string | null;
  skipped: InvoicePlanLine[];
  advanceAppliedPaise: number;
  advanceAppliedDisplay: string;
};

export type Invoice = {
  invoiceId: string;
  invoiceNumber: string;
  studentId: string;
  studentName: string;
  studentCode: string;
  feeItemId: string | null;
  feeName: string;
  billingType: BillingType;
  periodLabel: string | null;
  description: string;
  invoiceDate: string;
  dueDate: string | null;
  amountPaise: number;
  amountDisplay: string;
  taxableDisplay: string;
  cgstDisplay: string;
  sgstDisplay: string;
  gstIncluded: boolean;
  paidPaise: number;
  paidDisplay: string;
  discountPaise: number;
  discountDisplay: string;
  balancePaise: number;
  balanceDisplay: string;
  status: InvoiceStatus;
  statusLabel: string;
  isOverdue: boolean;
  levelCode: string | null;
  centreName: string | null;
  source: string;
  batchId: string | null;
  createdAt: string | null;
  createdByName: string | null;
  cancelledAt: string | null;
  cancelledByName: string | null;
  cancelReason: string | null;
  // 2026-11-27 (billing Release 2).
  invoiceType?: "ADMISSION" | "MONTHLY_TUITION" | "STUDY_MATERIAL" | "SALE" | "LATE_FEE" | "OTHER";
  invoiceTypeLabel?: string;
  lineCount?: number;
  grossPaise?: number;
  grossDisplay?: string;
  invoiceDiscountPaise?: number;
  invoiceDiscountDisplay?: string;
  invoiceDiscountReason?: string | null;
  discountApprovedByName?: string | null;
  parentInvoiceId?: string | null;
  sourceKey?: string | null;
  periodKey?: string | null;
};

export type InvoiceFilters = {
  status?: string;
  feeItemId?: string;
  period?: string;
  centreId?: string;
  studentId?: string;
  batchId?: string;
  dateFrom?: string;
  dateTo?: string;
  search?: string;
  invoiceType?: string;
};

export type InvoiceList = {
  page: number;
  pageSize: number;
  totalCount: number;
  totals: { amountDisplay: string; paidDisplay: string; discountDisplay: string; balanceDisplay: string };
  invoices: Invoice[];
};

export type InvoiceStudentOption = {
  studentId: string;
  studentName: string;
  studentCode: string;
  customId: string | null;
  levelCode: string | null;
  moduleCode: string | null;
  teacherName: string | null;
  centreId: string | null;
  centreName: string | null;
  batches: { batchId: string; batchName: string }[];
  isActive: boolean;
};

function CleanFilters(filters: InvoiceFilters): InvoiceFilters {
  return Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined && value !== null && value !== "" && value !== "ALL")) as InvoiceFilters;
}

export async function listInvoiceStudentOptions(): Promise<InvoiceStudentOption[]> {
  const { data } = await api.get<{ students: InvoiceStudentOption[] }>("/admin/payments/invoices/student-options");
  return data.students;
}

export async function previewInvoices(payload: InvoiceRunRequest): Promise<InvoicePreview> {
  const { data } = await api.post<InvoicePreview>("/admin/payments/invoices/preview", payload);
  return data;
}

export async function generateInvoices(payload: InvoiceRunRequest & { idempotencyKey: string }): Promise<InvoiceBatchResult> {
  const { data } = await api.post<InvoiceBatchResult>("/admin/payments/invoices/generate", payload);
  return data;
}

export async function listInvoices(filters: InvoiceFilters, page = 1, pageSize = 50): Promise<InvoiceList> {
  const { data } = await api.get<InvoiceList>("/admin/payments/invoices", { params: { ...CleanFilters(filters), page, pageSize } });
  return data;
}

export async function getInvoice(invoiceId: string): Promise<Invoice & { snapshot: Record<string, unknown> }> {
  const { data } = await api.get(`/admin/payments/invoices/${invoiceId}`);
  return data;
}

export async function cancelInvoice(invoiceId: string, reason: string): Promise<Invoice & { movedToAdvancePaise: number; movedToAdvanceDisplay: string }> {
  const { data } = await api.post(`/admin/payments/invoices/${invoiceId}/cancel`, { reason });
  return data;
}

export async function downloadInvoicePdf(invoiceId: string): Promise<Blob> {
  const { data } = await api.get(`/admin/payments/invoices/${invoiceId}/pdf`, { responseType: "blob" });
  return data;
}

export async function downloadInvoicesPdf(payload: { invoiceIds?: string[]; filters?: InvoiceFilters }): Promise<Blob> {
  const body = { invoiceIds: payload.invoiceIds, filters: payload.filters ? CleanFilters(payload.filters) : undefined };
  const { data } = await api.post("/admin/payments/invoices/pdf", body, { responseType: "blob" });
  return data;
}

export async function downloadInvoicesExcel(filters: InvoiceFilters): Promise<Blob> {
  const { data } = await api.get("/admin/payments/invoices/export", { params: CleanFilters(filters), responseType: "blob" });
  return data;
}

export function saveBlob(blob: Blob, fileName: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = fileName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 4000);
}


// ---------------------------------------------------------------------------
// 2026-10-08 (Payments Phase 3): payments received, receipts, advances and
// each student's account.
// ---------------------------------------------------------------------------

export type PaymentMethodCode = "CASH" | "UPI" | "CHEQUE" | "NET_BANKING" | "BANK_TRANSFER" | "CREDIT_CARD" | "DEBIT_CARD" | "RAZORPAY" | "OTHERS";

export const COUNTER_METHODS: { value: PaymentMethodCode; label: string; needsReference: boolean }[] = [
  { value: "CASH", label: "Cash", needsReference: false },
  { value: "UPI", label: "UPI", needsReference: true },
  { value: "CHEQUE", label: "Cheque", needsReference: true },
  { value: "NET_BANKING", label: "Net Banking", needsReference: true },
  // 2026-12-02: NEFT, IMPS or RTGS into the bank account on the invoice.
  { value: "BANK_TRANSFER", label: "Bank Transfer", needsReference: true },
  { value: "CREDIT_CARD", label: "Credit Card", needsReference: false },
  { value: "DEBIT_CARD", label: "Debit Card", needsReference: false },
  { value: "OTHERS", label: "Others", needsReference: false },
];

export type PaymentAllocationView = {
  allocationId: string;
  invoiceId: string;
  invoiceNumber: string;
  feeName: string;
  periodLabel: string | null;
  amountPaise: number;
  amountDisplay: string;
  discountPaise: number;
  discountDisplay: string;
  kind: "DIRECT" | "ADVANCE";
  released: boolean;
  releaseReason: string | null;
  invoiceStatus: InvoiceStatus;
  invoiceBalanceDisplay: string;
};

export type Payment = {
  paymentId: string;
  receiptNumber: string;
  studentId: string;
  studentName: string;
  studentCode: string;
  centreName: string | null;
  paymentDate: string;
  payBy: string | null;
  receivedByUserId: string | null;
  receivedByName: string | null;
  amountPaise: number;
  amountDisplay: string;
  discountPaise: number;
  discountDisplay: string;
  discountReason: string | null;
  advancePaise: number;
  advanceDisplay: string;
  note: string | null;
  channel: "COUNTER" | "ONLINE";
  status: "RECORDED" | "CANCELLED";
  statusLabel: string;
  methods: { method: PaymentMethodCode; methodLabel: string; amountPaise: number; amountDisplay: string; reference: string | null }[];
  methodSummary: string;
  invoiceNumbers: string[];
  source: string;
  createdAt: string | null;
  createdByName: string | null;
  editedAt: string | null;
  editedByName: string | null;
  cancelledAt: string | null;
  cancelledByName: string | null;
  cancelReason: string | null;
  allocations?: PaymentAllocationView[];
  replayed?: boolean;
};

export type PaymentInput = {
  paymentDate?: string | null;
  payBy?: string | null;
  receivedByUserId?: string | null;
  note?: string | null;
  allocations: { invoiceId: string; amountPaise: number; discountPaise: number }[];
  methods: { method: PaymentMethodCode; amountPaise: number; reference?: string | null }[];
  discountReason?: string | null;
  keepAdvance?: boolean;
  // 2026-12-03: held money used toward the ticked invoices.
  heldPaise?: number;
};

export type StatementEntry = {
  type: "INVOICE" | "PAYMENT" | "REFUND";
  id: string;
  number: string;
  date: string;
  description: string;
  chargePaise: number;
  creditPaise: number;
  chargeDisplay: string | null;
  creditDisplay: string | null;
  cancelled: boolean;
  amountDisplay: string;
  balancePaise: number;
  balanceDisplay: string;
};

export type StudentAccount = {
  student: {
    studentId: string;
    name: string;
    studentCode: string;
    customId: string | null;
    levelCode: string | null;
    centreName: string | null;
    parentName: string | null;
    mobile: string | null;
    isActive: boolean;
  };
  totals: {
    invoicedPaise: number; invoicedDisplay: string;
    receivedPaise: number; receivedDisplay: string;
    discountPaise: number; discountDisplay: string;
    duePaise: number; dueDisplay: string;
    overduePaise: number; overdueDisplay: string;
    // Held money: a cancelled invoice's payment, or a parent paying twice.
    advancePaise: number; advanceDisplay: string;
    refundedPaise: number; refundedDisplay: string;
  };
  receiptNumbering: { numberingReady: boolean; nextNumber: string | null };
  // 2026-12-03: an online payment the parent started in the last 30 minutes.
  onlineInProgress: { orderRef: string; status: string; amountDisplay: string; invoiceNumbers: string[]; startedAt: string | null }[];
  unpaidInvoices: Invoice[];
  invoices: Invoice[];
  payments: Payment[];
  statement: StatementEntry[];
};

export type PaymentFilters = {
  status?: string;
  method?: string;
  receivedBy?: string;
  centreId?: string;
  studentId?: string;
  dateFrom?: string;
  dateTo?: string;
  search?: string;
};

export type PaymentList = {
  page: number;
  pageSize: number;
  totalCount: number;
  totals: { receivedDisplay: string; discountDisplay: string; byMethod: { method: PaymentMethodCode; methodLabel: string; amountDisplay: string; amountPaise: number }[] };
  payments: Payment[];
};

function CleanPaymentFilters(filters: PaymentFilters): PaymentFilters {
  return Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined && value !== null && value !== "" && value !== "ALL")) as PaymentFilters;
}

export async function getStudentAccount(studentId: string): Promise<StudentAccount> {
  const { data } = await api.get<StudentAccount>(`/admin/payments/students/${studentId}/account`);
  return data;
}

export async function listPaymentStaff(): Promise<{ staff: { userId: string; name: string }[]; currentUserId: string }> {
  const { data } = await api.get("/admin/payments/staff");
  return data;
}

export async function recordPayment(payload: PaymentInput & { studentId: string; idempotencyKey: string }): Promise<Payment> {
  const { data } = await api.post<Payment>("/admin/payments/receipts", payload);
  return data;
}

// 2026-12-02: Collections > UPI And Bank Payments. Payments made with the UPI
// QR or bank details on the invoice, confirmed by the office: one receipt
// per row, exactly as Record Payment makes it.
export type ConfirmPaymentRow = {
  invoiceId: string;
  amountPaise: number;
  method: "UPI" | "BANK_TRANSFER";
  reference: string;
  paymentDate: string | null;
  idempotencyKey: string;
};

export type ConfirmPaymentResult =
  | { invoiceId: string; ok: true; replayed: boolean; paymentId: string; receiptNumber: string; amountDisplay: string; advanceDisplay: string | null }
  | { invoiceId: string; ok: false; code: string | null; message: string | null };

export async function confirmPayments(rows: ConfirmPaymentRow[]): Promise<{ recorded: number; failed: number; results: ConfirmPaymentResult[] }> {
  const { data } = await api.post<{ recorded: number; failed: number; results: ConfirmPaymentResult[] }>("/admin/payments/confirm-payments", { rows });
  return data;
}

export async function editPayment(paymentId: string, payload: PaymentInput & { reason: string }): Promise<Payment> {
  const { data } = await api.put<Payment>(`/admin/payments/receipts/${paymentId}`, payload);
  return data;
}

export async function cancelPayment(paymentId: string, reason: string): Promise<Payment> {
  const { data } = await api.post<Payment>(`/admin/payments/receipts/${paymentId}/cancel`, { reason });
  return data;
}

export async function getPayment(paymentId: string): Promise<Payment> {
  const { data } = await api.get<Payment>(`/admin/payments/receipts/${paymentId}`);
  return data;
}

export async function listPayments(filters: PaymentFilters, page = 1, pageSize = 50): Promise<PaymentList> {
  const { data } = await api.get<PaymentList>("/admin/payments/receipts", { params: { ...CleanPaymentFilters(filters), page, pageSize } });
  return data;
}

export async function applyStudentAdvance(studentId: string): Promise<{ appliedPaise: number; appliedDisplay: string }> {
  const { data } = await api.post(`/admin/payments/students/${studentId}/apply-advance`);
  return data;
}

export type HeldResult = { appliedPaise: number; appliedDisplay: string; invoiceNumbers: string[]; heldLeftPaise: number; heldLeftDisplay: string };

/** 2026-12-03: held money pays the ticked invoices in full, nothing received now. */
export async function payWithHeldMoney(studentId: string, invoiceIds: string[]): Promise<HeldResult> {
  const { data } = await api.post<HeldResult>(`/admin/payments/students/${encodeURIComponent(studentId)}/use-held`, { invoiceIds });
  return data;
}

export const REFUND_METHODS: { value: string; label: string; needsReference: boolean }[] = [
  { value: "UPI", label: "UPI", needsReference: true },
  { value: "BANK_TRANSFER", label: "Bank Transfer", needsReference: true },
  { value: "CASH", label: "Cash", needsReference: false },
  { value: "RAZORPAY", label: "Razorpay Refund", needsReference: true },
  { value: "CHEQUE", label: "Cheque", needsReference: true },
  { value: "OTHERS", label: "Others", needsReference: false },
];

export type RefundInput = { amountPaise: number; method: string; reference?: string | null; reason: string; refundDate?: string | null };

/** 2026-12-03: held money given back to the family. */
export async function refundHeldMoney(studentId: string, payload: RefundInput): Promise<{ refundedPaise: number; refundedDisplay: string; heldLeftPaise: number; heldLeftDisplay: string }> {
  const { data } = await api.post(`/admin/payments/students/${encodeURIComponent(studentId)}/refund-held`, payload);
  return data;
}

export async function applyAdvanceForAll(): Promise<{ students: number; appliedPaise: number; appliedDisplay: string }> {
  const { data } = await api.post("/admin/payments/advance/apply-all");
  return data;
}

export async function downloadReceiptPdf(paymentId: string): Promise<Blob> {
  const { data } = await api.get(`/admin/payments/receipts/${paymentId}/pdf`, { responseType: "blob" });
  return data;
}

export async function downloadReceiptsPdf(payload: { paymentIds?: string[]; filters?: PaymentFilters }): Promise<Blob> {
  const body = { paymentIds: payload.paymentIds, filters: payload.filters ? CleanPaymentFilters(payload.filters) : undefined };
  const { data } = await api.post("/admin/payments/receipts/pdf", body, { responseType: "blob" });
  return data;
}

export async function downloadPaymentsExcel(filters: PaymentFilters): Promise<Blob> {
  const { data } = await api.get("/admin/payments/receipts/export", { params: CleanPaymentFilters(filters), responseType: "blob" });
  return data;
}

// ---------------------------------------------------------------------------
// 2026-10-08 (Payments Phase 4): reports and expenses.
// ---------------------------------------------------------------------------

export type MoneyValue = { paise: number; display: string };
export type MethodTotal = MoneyValue & { method: PaymentMethodCode; methodLabel: string };
export type DuesBucketKey = "NOT_DUE" | "D0_30" | "D31_60" | "D61_90" | "D90_PLUS";

// 2026-12-29: internal use bills inside a total; All Payments lists students only.
export type InternalShare = MoneyValue & { count: number };

export type PaymentsOverview = {
  today: string;
  todayCollected: MoneyValue;
  todayPaymentCount: number;
  todayByMethod: MethodTotal[];
  todayInternalBills: InternalShare | null;
  thisMonthLabel: string;
  thisMonthCollected: MoneyValue;
  lastMonthLabel: string;
  lastMonthCollected: MoneyValue;
  lastMonthToDateCollected: MoneyValue;
  lastMonthToDateLabel: string;
  thisMonthSpent: MoneyValue;
  thisMonthNet: MoneyValue;
  due: MoneyValue;
  overdue: MoneyValue;
  studentsWithDues: number;
  unpaidInvoices: number;
  buckets: (MoneyValue & { bucket: DuesBucketKey; label: string })[];
  advanceHeld: MoneyValue;
  series: { month: string; label: string; collected: MoneyValue; spent: MoneyValue }[];
  recentPayments: Payment[];
};

export type CollectionFilters = { dateFrom?: string; dateTo?: string; method?: string; receivedBy?: string; centreId?: string };

export type CollectionsReport = {
  dateFrom: string;
  dateTo: string;
  total: MoneyValue;
  discount: MoneyValue;
  paymentCount: number;
  internalBills: InternalShare | null;
  byMethod: MethodTotal[];
  byStaff: (MoneyValue & { userId: string | null; name: string; paymentCount: number; byMethod: MethodTotal[] })[];
  byDay: (MoneyValue & { date: string; paymentCount: number; byMethod: MethodTotal[] })[];
  // studentId is null on an internal bill (2026-12-29).
  payments: (Omit<Payment, "studentId"> & { studentId: string | null; inFilterPaise: number; inFilterDisplay: string })[];
  paymentsTruncated: boolean;
};

export type DuesFilters = { centreId?: string; levelCode?: string; feeItemId?: string; bucket?: string; search?: string; activeOnly?: string; sort?: string };

export type DuesStudent = {
  studentId: string;
  studentName: string;
  studentCode: string;
  customId: string | null;
  parentName: string | null;
  mobile: string | null;
  centreName: string | null;
  levelCode: string | null;
  isActive: boolean;
  invoices: {
    invoiceId: string;
    invoiceNumber: string;
    feeName: string;
    periodLabel: string | null;
    invoiceDate: string;
    dueDate: string | null;
    daysOverdue: number;
    bucket: DuesBucketKey;
    bucketLabel: string;
    balancePaise: number;
    balanceDisplay: string;
    amountDisplay: string;
  }[];
  duePaise: number;
  dueDisplay: string;
  overduePaise: number;
  overdueDisplay: string;
  maxDaysOverdue: number;
  oldestDueDate: string | null;
  bucket: DuesBucketKey;
  bucketLabel: string;
  advancePaise: number;
  advanceDisplay: string;
};

export type DuesReport = {
  asOf: string;
  studentCount: number;
  invoiceCount: number;
  total: MoneyValue;
  overdue: MoneyValue;
  buckets: (MoneyValue & { bucket: DuesBucketKey; label: string })[];
  students: DuesStudent[];
};

export type ExpenseCategory = { categoryId: string; name: string; displayOrder: number; isActive: boolean; expenseCount: number };

export type Expense = {
  expenseId: string;
  expenseNumber: string;
  expenseDate: string;
  categoryId: string | null;
  categoryName: string;
  item: string;
  vendor: string | null;
  billNumber: string | null;
  details: string | null;
  note: string | null;
  centreId: string | null;
  centreName: string | null;
  amountPaise: number;
  amountDisplay: string;
  methods: { method: PaymentMethodCode; methodLabel: string; amountPaise: number; amountDisplay: string; reference: string | null }[];
  methodSummary: string;
  status: "RECORDED" | "CANCELLED";
  statusLabel: string;
  createdAt: string | null;
  createdByName: string | null;
  editedAt: string | null;
  editedByName: string | null;
  cancelledAt: string | null;
  cancelledByName: string | null;
  cancelReason: string | null;
  replayed?: boolean;
};

export type ExpenseInput = {
  expenseDate?: string | null;
  categoryId: string;
  item: string;
  vendor?: string | null;
  billNumber?: string | null;
  details?: string | null;
  note?: string | null;
  centreId?: string | null;
  methods: { method: PaymentMethodCode; amountPaise: number; reference?: string | null }[];
};

export type ExpenseFilters = { status?: string; month?: string; dateFrom?: string; dateTo?: string; categoryId?: string; centreId?: string; method?: string; search?: string };

export type ExpenseList = {
  page: number;
  pageSize: number;
  totalCount: number;
  totals: {
    totalPaise: number;
    totalDisplay: string;
    byCategory: { categoryName: string; amountPaise: number; amountDisplay: string; count: number }[];
    byMethod: { method: PaymentMethodCode; methodLabel: string; amountPaise: number; amountDisplay: string }[];
  };
  expenses: Expense[];
};

function CleanParams<T extends Record<string, string | undefined>>(filters: T): Partial<T> {
  return Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined && value !== null && value !== "" && value !== "ALL")) as Partial<T>;
}

export async function getPaymentsOverview(): Promise<PaymentsOverview> {
  const { data } = await api.get<PaymentsOverview>("/admin/payments/reports/overview");
  return data;
}

export async function getCollectionsReport(filters: CollectionFilters): Promise<CollectionsReport> {
  const { data } = await api.get<CollectionsReport>("/admin/payments/reports/collections", { params: CleanParams(filters) });
  return data;
}

export async function downloadCollectionsExcel(filters: CollectionFilters): Promise<Blob> {
  const { data } = await api.get("/admin/payments/reports/collections/export", { params: CleanParams(filters), responseType: "blob" });
  return data;
}

export async function downloadCollectionsPdf(filters: CollectionFilters): Promise<Blob> {
  const { data } = await api.get("/admin/payments/reports/collections/pdf", { params: CleanParams(filters), responseType: "blob" });
  return data;
}

export async function getDuesReport(filters: DuesFilters): Promise<DuesReport> {
  const { data } = await api.get<DuesReport>("/admin/payments/reports/dues", { params: CleanParams(filters) });
  return data;
}

export async function downloadDuesExcel(filters: DuesFilters): Promise<Blob> {
  const { data } = await api.get("/admin/payments/reports/dues/export", { params: CleanParams(filters), responseType: "blob" });
  return data;
}

export async function listExpenseCategories(): Promise<ExpenseCategory[]> {
  const { data } = await api.get<{ categories: ExpenseCategory[] }>("/admin/payments/expense-categories");
  return data.categories;
}

export async function createExpenseCategory(name: string): Promise<ExpenseCategory> {
  const { data } = await api.post<ExpenseCategory>("/admin/payments/expense-categories", { name });
  return data;
}

export async function updateExpenseCategory(categoryId: string, payload: { name?: string; isActive?: boolean; reason?: string | null }): Promise<ExpenseCategory> {
  const { data } = await api.patch<ExpenseCategory>(`/admin/payments/expense-categories/${categoryId}`, payload);
  return data;
}

export async function getExpense(expenseId: string): Promise<Expense> {
  const { data } = await api.get<Expense>(`/admin/payments/expenses/${encodeURIComponent(expenseId)}`);
  return data;
}

export async function listExpenses(filters: ExpenseFilters, page = 1, pageSize = 50): Promise<ExpenseList> {
  const { data } = await api.get<ExpenseList>("/admin/payments/expenses", { params: { ...CleanParams(filters), page, pageSize } });
  return data;
}

export async function createExpense(payload: ExpenseInput & { idempotencyKey: string }): Promise<Expense> {
  const { data } = await api.post<Expense>("/admin/payments/expenses", payload);
  return data;
}

export async function editExpense(expenseId: string, payload: ExpenseInput & { reason: string }): Promise<Expense> {
  const { data } = await api.put<Expense>(`/admin/payments/expenses/${expenseId}`, payload);
  return data;
}

export async function cancelExpense(expenseId: string, reason: string): Promise<Expense> {
  const { data } = await api.post<Expense>(`/admin/payments/expenses/${expenseId}/cancel`, { reason });
  return data;
}

export async function downloadExpensesExcel(filters: ExpenseFilters): Promise<Blob> {
  const { data } = await api.get("/admin/payments/expenses/export", { params: CleanParams(filters), responseType: "blob" });
  return data;
}


// ---------------------------------------------------------------------------
// 2026-10-09 (Payments Phase 5): online payments -- the switches, the Online
// Payments log and parent pay links.
// ---------------------------------------------------------------------------

export type OnlineSettings = {
  studentFeesEnabled: boolean;
  onlinePaymentsEnabled: boolean;
  onlinePaymentsLive: boolean;
  keyMode: "TEST" | "LIVE" | null;
  keyIdMasked: string | null;
  keysReady: boolean;
  webhookSecretSet: boolean;
  receiptNumberingReady: boolean;
  problems: string[];
  webhookPath: string;
  webhookEvents: string[];
  updatedAt: string | null;
};

export type OnlineOrderStatus = "CREATED" | "ABANDONED" | "FAILED" | "PAID" | "ATTENTION";

export type OnlineOrder = {
  orderRef: string;
  razorpayOrderId: string;
  razorpayPaymentId: string | null;
  studentId: string;
  studentName: string;
  studentCode: string | null;
  amountPaise: number;
  amountDisplay: string;
  invoices: { invoiceId: string; invoiceNumber: string; amountPaise: number; amountDisplay: string }[];
  source: "STUDENT" | "PAY_LINK";
  sourceLabel: string;
  keyMode: "TEST" | "LIVE";
  status: OnlineOrderStatus;
  statusLabel: string;
  methodDetail: string | null;
  lastError: string | null;
  paymentId: string | null;
  receiptNumber: string | null;
  receiptStatus: string | null;
  createdAt: string | null;
  paidAt: string | null;
  events?: { eventId: string; source: string; type: string; label: string; detail: string | null; razorpayPaymentId: string | null; createdAt: string | null }[];
};

export type OnlineOrderFilters = { status?: string; source?: string; studentId?: string; dateFrom?: string; dateTo?: string; search?: string };

export type OnlineOrderList = {
  page: number;
  pageSize: number;
  totalCount: number;
  counts: Record<OnlineOrderStatus, number>;
  paidDisplay: string;
  orders: OnlineOrder[];
  settings: OnlineSettings;
};

export type PayLink = {
  linkId: string;
  token: string;
  path: string;
  status: "ACTIVE" | "REVOKED" | "EXPIRED";
  expiresAt: string | null;
  openCount: number;
  lastOpenedAt: string | null;
  createdAt: string | null;
};

export async function getOnlineSettings(): Promise<OnlineSettings> {
  const { data } = await api.get<OnlineSettings>("/admin/payments/online/settings");
  return data;
}

export async function updateOnlineSettings(payload: { studentFeesEnabled?: boolean; onlinePaymentsEnabled?: boolean }): Promise<OnlineSettings> {
  const { data } = await api.put<OnlineSettings>("/admin/payments/online/settings", payload);
  return data;
}

export async function listOnlineOrders(filters: OnlineOrderFilters, page = 1, pageSize = 50): Promise<OnlineOrderList> {
  const { data } = await api.get<OnlineOrderList>("/admin/payments/online/orders", { params: { ...filters, page, pageSize } });
  return data;
}

export async function getOnlineOrder(orderRef: string): Promise<OnlineOrder> {
  const { data } = await api.get<OnlineOrder>(`/admin/payments/online/orders/${encodeURIComponent(orderRef)}`);
  return data;
}

export async function checkOnlineOrder(orderRef: string): Promise<OnlineOrder> {
  const { data } = await api.post<OnlineOrder>(`/admin/payments/online/orders/${encodeURIComponent(orderRef)}/check`);
  return data;
}

export async function getStudentPayLink(studentId: string): Promise<{ link: PayLink | null; onlinePaymentsLive: boolean }> {
  const { data } = await api.get(`/admin/payments/students/${encodeURIComponent(studentId)}/pay-link`);
  return data;
}

export async function createStudentPayLink(studentId: string): Promise<{ link: PayLink; onlinePaymentsLive: boolean }> {
  const { data } = await api.post(`/admin/payments/students/${encodeURIComponent(studentId)}/pay-link`);
  return data;
}

export async function revokePayLink(linkId: string): Promise<{ link: PayLink }> {
  const { data } = await api.post(`/admin/payments/pay-links/${encodeURIComponent(linkId)}/revoke`);
  return data;
}


// ---------------------------------------------------------------------------
// 2026-10-09 (Payments revamp R1): Payments Home and the ⌘K search.
// ---------------------------------------------------------------------------

export type PaymentsHome = {
  today: string;
  billing: HomeBilling;
  followUps: HomeFollowUps;
  insights: HomeInsights;
  activity: ActivityItem[];
  todayCollected: MoneyValue;
  todayPaymentCount: number;
  todayByMethod: MethodTotal[];
  todayInternalBills: InternalShare | null;
  thisMonthLabel: string;
  thisMonthCollected: MoneyValue;
  lastMonthLabel: string;
  lastMonthCollected: MoneyValue;
  lastMonthToDateCollected: MoneyValue;
  lastMonthToDateLabel: string;
  due: MoneyValue;
  overdue: MoneyValue;
  studentsWithDues: number;
  studentsOverdue: number;
  unpaidInvoices: number;
  advanceHeld: MoneyValue;
  attention: {
    online: OnlineOrder[];
    failedToday: number;
    overdueStudents: { studentId: string; studentName: string; studentCode: string; mobile: string | null; overdue: MoneyValue; due: MoneyValue; maxDaysOverdue: number; invoiceCount: number }[];
    setup: { key: string; text: string; href: string }[];
    // 2026-12-03: money held for students, to use on dues or give back.
    advance: { students: number; held: MoneyValue; usable: MoneyValue; names: string[]; rows: { studentId: string; studentName: string; studentCode: string | null; held: MoneyValue; canPayDuesPaise: number }[] } | null;
    // 2026-12-03: the payments check, run by itself.
    checks: { key: string; count: number; text: string; examples: string[] }[];
    // 2026-12-09: today's fee reminders, waiting to go at 5 pm.
    reminders: { families: number; title: string; goesAt: string; isToday: boolean; sendAt: string; amountDisplay: string } | null;
    // 2026-12-29: internal use billed and not paid yet.
    internalBills: { count: number; paise: number; display: string } | null;
  };
  online: { live: boolean; enabled: boolean; keyMode: "TEST" | "LIVE" | null; recent: (OnlineOrder & { displayStatus: OnlineOrderStatus })[] };
  recentPayments: Payment[];
};

export type PaymentsSearchResult = {
  query: string;
  students: { studentId: string; name: string; studentCode: string; customId: string | null; parentName: string | null; mobile: string | null; centreName: string | null; isActive: boolean; due: MoneyValue; advance: MoneyValue }[];
  invoices: { invoiceId: string; invoiceNumber: string; studentId: string; studentName: string; studentCode: string; feeName: string; periodLabel: string | null; amountDisplay: string; balanceDisplay: string; status: InvoiceStatus; statusLabel: string; isOverdue: boolean }[];
  receipts: { paymentId: string; receiptNumber: string; studentId: string; studentName: string; studentCode: string; paymentDate: string; amountDisplay: string; status: "RECORDED" | "CANCELLED"; channel: "COUNTER" | "ONLINE"; references: string[] }[];
  online: { orderRef: string; razorpayOrderId: string; razorpayPaymentId: string | null; studentId: string; studentName: string; amountDisplay: string; status: OnlineOrderStatus; statusLabel: string; receiptNumber: string | null }[];
  expenses: { expenseId: string; expenseNumber: string; expenseDate: string; item: string; vendor: string | null; categoryName: string; amountDisplay: string; status: "RECORDED" | "CANCELLED" }[];
};

export async function getPaymentsHome(): Promise<PaymentsHome> {
  const { data } = await api.get<PaymentsHome>("/admin/payments/home");
  return data;
}

export async function searchPayments(q: string): Promise<PaymentsSearchResult> {
  const { data } = await api.get<PaymentsSearchResult>("/admin/payments/search", { params: { q } });
  return data;
}


// ---------------------------------------------------------------------------
// 2026-10-09 (Payments revamp R2): Quick Pay. (Day Close removed 2026-12-03.)
// ---------------------------------------------------------------------------

export async function getQuickPayDefaults(): Promise<{ lastMethod: PaymentMethodCode | null }> {
  const { data } = await api.get("/admin/payments/quick-pay/defaults");
  return data;
}


// ---------------------------------------------------------------------------
// 2026-10-09 (Payments revamp R3): monthly billing.
// ---------------------------------------------------------------------------

export type BillingMode = "INDIA" | "INTERNATIONAL" | "EXEMPT";
export const BILLING_MODE_LABELS: Record<BillingMode, string> = { INDIA: "India", INTERNATIONAL: "International", EXEMPT: "No monthly fee" };

export type BillingFee = MoneyValue & { feeItemId: string; name: string; isActive: boolean };

// 2026-11-26 (billing Release 1): students admitted before the cut-off keep
// the existing fee; students admitted from it pay the new fee.
export type RateGroup = "EXISTING" | "NEW";
export type RateGroupSource = "SET_BY_ADMIN" | "ADMISSION_DATE" | "ADDED_ON";
export type RateGroupInfo = {
  rateGroup: RateGroup;
  rateGroupLabel: string;
  rateGroupSource: RateGroupSource;
  rateGroupSourceLabel: string;
  admissionDate: string | null;
};

export type BillingSettings = {
  indiaFee: BillingFee | null;
  internationalFee: BillingFee | null;
  indiaNewFee: BillingFee | null;
  internationalNewFee: BillingFee | null;
  newRateFrom: string;
  newRateFromLabel: string;
  groupCounts: Record<"INDIA" | "INTERNATIONAL", Record<RateGroup, number>>;
  autoDraftsEnabled: boolean;
  autoFromPeriod: string | null;
  autoFromLabel: string | null;
  nextAutoLabel: string | null;
  lastAutoPeriod: string | null;
  lastAutoLabel: string | null;
  lastAutoAt: string | null;
  monthlyFeeItems: BillingFee[];
  counts: Record<BillingMode, number>;
  problems: string[];
};

export type BillingStudent = {
  studentId: string;
  studentName: string;
  studentCode: string;
  levelCode: string | null;
  centreName: string | null;
  isActive: boolean;
  billingMode: BillingMode;
} & RateGroupInfo;

export type BillingMonthStudent = Omit<BillingStudent, "billingMode"> & { billingMode: BillingMode; billingModeLabel: string; fee: BillingFee | null };

export type BillingDraft = BillingMonthStudent & {
  draftId: string;
  status: "DRAFT" | "HELD" | "RELEASED" | "DROPPED";
  source: "AUTO" | "ADMIN";
  issue: string | null;
  advanceToApply: MoneyValue;
  dueAfterAdvance: MoneyValue;
  releasedInvoiceId: string | null;
  releasedInvoiceNumber: string | null;
  releasedAt: string | null;
  releasedByName: string | null;
  dropReason: string | null;
  // 2026-12-03: why the student was held back from the month (status HELD).
  holdReason: string | null;
  droppedAt: string | null;
  droppedByName: string | null;
  createdAt: string | null;
};

export type BillingMonth = {
  period: string;
  periodLabel: string;
  isCurrent: boolean;
  previousPeriod: string;
  nextPeriod: string | null;
  invoiceDate: string;
  dueDate: string;
  settings: {
    indiaFee: BillingFee | null;
    internationalFee: BillingFee | null;
    indiaNewFee: BillingFee | null;
    internationalNewFee: BillingFee | null;
    newRateFromLabel: string;
    autoDraftsEnabled: boolean;
    autoFromLabel: string | null;
  };
  problems: string[];
  counts: { waiting: number; ready: number; withIssue: number; released: number; dropped: number; held: number; invoiced: number; notBilled: number; exempt: number; activeStudents: number };
  readyTotal: MoneyValue;
  readyAdvance: MoneyValue;
  drafts: BillingDraft[];
  notBilled: BillingMonthStudent[];
  exempt: BillingMonthStudent[];
};

export type BillingReleaseResult = {
  released: number;
  notReleased: { studentName: string; reason: string }[];
  replayed: boolean;
  batch: InvoiceBatchResult | null;
  month: BillingMonth;
};

export type HomeBilling = { period: string; periodLabel: string; waiting: number; held: number; notBilled: number; feesReady: boolean; autoDraftsEnabled: boolean; autoFromLabel: string | null };

export type StudentBillingState = RateGroupInfo & { fee: BillingFee | null; billingMode: BillingMode; billingModeLabel: string; period: string; periodLabel: string; state: "INVOICED" | "DRAFT" | "HELD" | "DROPPED" | "NOT_BILLED" | "EXEMPT"; invoiceNumber: string | null; dropReason: string | null; holdReason?: string | null };

export async function getBillingSettings(): Promise<BillingSettings> {
  const { data } = await api.get<BillingSettings>("/admin/payments/billing/settings");
  return data;
}

export async function updateBillingSettings(payload: {
  indiaFeeItemId?: string | null;
  internationalFeeItemId?: string | null;
  indiaNewFeeItemId?: string | null;
  internationalNewFeeItemId?: string | null;
  newRateFrom?: string;
  autoDraftsEnabled?: boolean;
}): Promise<BillingSettings> {
  const { data } = await api.put<BillingSettings>("/admin/payments/billing/settings", payload);
  return data;
}

export async function listBillingStudents(): Promise<BillingStudent[]> {
  const { data } = await api.get<{ students: BillingStudent[] }>("/admin/payments/billing/students");
  return data.students;
}

export async function setBillingModes(payload: { studentIds: string[]; mode: BillingMode }): Promise<{ studentsSelected: number; studentsChanged: number; mode: BillingMode; modeLabel: string }> {
  const { data } = await api.post("/admin/payments/billing/students/mode", payload);
  return data;
}

export async function setBillingRateGroups(payload: { studentIds: string[]; group: RateGroup | "AUTO"; reason: string }): Promise<{ studentsSelected: number; studentsChanged: number; group: RateGroup | "AUTO"; groupLabel: string }> {
  const { data } = await api.post("/admin/payments/billing/students/rate-group", payload);
  return data;
}

export async function getStudentBilling(studentId: string): Promise<StudentBillingState> {
  const { data } = await api.get<StudentBillingState>(`/admin/payments/billing/students/${encodeURIComponent(studentId)}`);
  return data;
}

export async function getBillingMonth(period?: string): Promise<BillingMonth> {
  const { data } = await api.get<BillingMonth>("/admin/payments/billing/month", { params: period ? { period } : {} });
  return data;
}

export async function createBillingDrafts(period: string, studentIds?: string[]): Promise<{ draftsCreated: number; held?: number; month: BillingMonth }> {
  const { data } = await api.post(`/admin/payments/billing/month/${encodeURIComponent(period)}/drafts`, studentIds ? { studentIds } : {});
  return data;
}

export async function releaseBillingDrafts(period: string, payload: { draftIds: string[]; idempotencyKey: string }): Promise<BillingReleaseResult> {
  const { data } = await api.post<BillingReleaseResult>(`/admin/payments/billing/month/${encodeURIComponent(period)}/release`, payload);
  return data;
}

export async function dropBillingDraft(draftId: string, reason: string): Promise<BillingMonth> {
  const { data } = await api.post<BillingMonth>(`/admin/payments/billing/drafts/${encodeURIComponent(draftId)}/drop`, { reason });
  return data;
}

/** 2026-12-03: bill a held-back student after all (the draft then waits to be released). */
export async function billAnywayDraft(draftId: string): Promise<BillingMonth> {
  const { data } = await api.post<BillingMonth>(`/admin/payments/billing/drafts/${encodeURIComponent(draftId)}/bill-anyway`);
  return data;
}

export async function restoreBillingDraft(draftId: string): Promise<BillingMonth> {
  const { data } = await api.post<BillingMonth>(`/admin/payments/billing/drafts/${encodeURIComponent(draftId)}/restore`);
  return data;
}


// ---------------------------------------------------------------------------
// 2026-10-09 (Payments revamp R4): follow-ups.
// ---------------------------------------------------------------------------

export type ContactChannel = "CALL" | "IN_PERSON" | "MESSAGE" | "OTHER";
export const CONTACT_CHANNELS: { value: ContactChannel; label: string }[] = [
  { value: "CALL", label: "Call" },
  { value: "IN_PERSON", label: "In person" },
  { value: "MESSAGE", label: "Message" },
  { value: "OTHER", label: "Other" },
];
export type ReminderTemplateKey = "GENTLE" | "FIRM" | "FINAL";
export const REMINDER_TEMPLATES: { value: ReminderTemplateKey; label: string }[] = [
  { value: "GENTLE", label: "Gentle" },
  { value: "FIRM", label: "Firm" },
  { value: "FINAL", label: "Final" },
];

export type FollowUpEntry = {
  id: string;
  kind: "CONTACT" | "REMINDER" | "NOTE";
  channel: ContactChannel | "IN_APP" | null;
  channelLabel: string | null;
  note: string | null;
  promiseDate: string | null;
  templateKey: ReminderTemplateKey | null;
  templateTitle: string | null;
  byName: string | null;
  at: string | null;
};

export type PromiseState = { date: string; state: "UPCOMING" | "TODAY" | "MISSED" | "KEPT"; madeAt: string | null; byName: string | null };

export type FollowUpState = {
  lastContact: FollowUpEntry | null;
  daysSinceContact: number | null;
  lastInAppAt: string | null;
  remindedRecently: boolean;
  promise: PromiseState | null;
  entryCount: number;
  // 2026-12-03: the last automatic WhatsApp fee reminder.
  lastWhatsApp: { title: string; at: string | null; status: "SENT" | "DELIVERED" | "READ"; statusLabel: string; daysAgo: number } | null;
};

export type FollowUpStudent = DuesStudent & { followUp: FollowUpState; suggestedTemplate: ReminderTemplateKey; priority: number };

export type FollowUpList = {
  asOf: string;
  view: string;
  views: { key: string; label: string; count: number }[];
  inAppAvailable: boolean;
  total: MoneyValue;
  overdue: MoneyValue;
  students: FollowUpStudent[];
};

export type StudentFollowUp = FollowUpState & {
  studentId: string;
  suggestedTemplate: ReminderTemplateKey;
  due: MoneyValue;
  overdue: MoneyValue;
  mobile: string | null;
  inAppAvailable: boolean;
  entries: FollowUpEntry[];
};

export type HomeFollowUps = { promisedToday: number; promisedTodayAmount: MoneyValue; promiseMissed: number; neverContactedOverdue: number };

export type ReminderTemplates = {
  templates: { key: ReminderTemplateKey; title: string; body: string; isDefault: boolean; updatedAt: string | null }[];
  placeholders: { key: string; label: string }[];
  suggestion: string;
};

export type RemindResult = { sent: number; skipped: { studentId: string; studentName: string; reason: string }[]; templateTitle: string; students: { studentId: string; studentName: string }[] };

function SiteOrigin(): string | undefined {
  return typeof window !== "undefined" ? window.location.origin : undefined;
}

export async function getFollowUps(params: { view?: string; search?: string }): Promise<FollowUpList> {
  const { data } = await api.get<FollowUpList>("/admin/payments/followups", { params: Object.fromEntries(Object.entries(params).filter(([, v]) => v)) });
  return data;
}

export async function getStudentFollowUp(studentId: string): Promise<StudentFollowUp> {
  const { data } = await api.get<StudentFollowUp>(`/admin/payments/followups/students/${encodeURIComponent(studentId)}`);
  return data;
}

export async function getReminderText(studentId: string, template: ReminderTemplateKey): Promise<{ text: string; templateKey: ReminderTemplateKey; suggestedTemplate: ReminderTemplateKey }> {
  const { data } = await api.get(`/admin/payments/followups/students/${encodeURIComponent(studentId)}/reminder`, { params: { template, origin: SiteOrigin() } });
  return data;
}

export async function addFollowUpNote(studentId: string, note: string): Promise<StudentFollowUp> {
  const { data } = await api.post<StudentFollowUp>(`/admin/payments/followups/students/${encodeURIComponent(studentId)}/notes`, { note });
  return data;
}

export async function logFollowUpContact(payload: { studentIds: string[]; channel: ContactChannel; note?: string | null; promiseDate?: string | null }): Promise<{ logged: number; channelLabel: string; promiseDate: string | null }> {
  const { data } = await api.post("/admin/payments/followups/contacts", payload);
  return data;
}

export async function remindInApp(payload: { studentIds: string[]; template: ReminderTemplateKey }): Promise<RemindResult> {
  const { data } = await api.post<RemindResult>("/admin/payments/followups/remind", { ...payload, origin: SiteOrigin() });
  return data;
}

export async function getReminderTemplates(): Promise<ReminderTemplates> {
  const { data } = await api.get<ReminderTemplates>("/admin/payments/followups/templates");
  return data;
}

export async function updateReminderTemplate(key: ReminderTemplateKey, body: string): Promise<ReminderTemplates> {
  const { data } = await api.put<ReminderTemplates>(`/admin/payments/followups/templates/${key}`, { body });
  return data;
}

export async function resetReminderTemplate(key: ReminderTemplateKey): Promise<ReminderTemplates> {
  const { data } = await api.post<ReminderTemplates>(`/admin/payments/followups/templates/${key}/reset`);
  return data;
}


// ---------------------------------------------------------------------------
// 2026-10-09 (Payments revamp R6): insights, unusual activity, the activity
// feed and the student statement PDF.
// ---------------------------------------------------------------------------

export type InsightMonth = {
  month: string;
  label: string;
  longLabel: string;
  invoiceCount: number;
  billed: MoneyValue;
  collected: MoneyValue;
  rate: number | null;
  moneyIn: MoneyValue;
  overdueAt: string;
  overdue: MoneyValue;
  overdueInvoices: number;
  averageDaysToPay: number | null;
};

export type UnusualKind = "DISCOUNT" | "CANCELLATIONS" | "BACKDATED";

export type UnusualItem = {
  key: string;
  kind: UnusualKind;
  kindLabel: string;
  at: string | null;
  actorName: string;
  title: string;
  detail: string;
  href: string | null;
  studentId: string | null;
  amount: MoneyValue | null;
  reviewed: { byName: string | null; at: string | null; note: string | null } | null;
};

export type InsightSettings = {
  discountAmount: MoneyValue;
  discountPercent: number;
  cancellationsPerDay: number;
  backdatedDays: number;
  updatedAt: string | null;
};

export type UnusualActivity = {
  days: number;
  windows: number[];
  settings: InsightSettings;
  openCount: number;
  reviewedCount: number;
  items: UnusualItem[];
};

export type PaymentsInsights = {
  today: string;
  thisMonthLabel: string;
  collection: {
    rate: number | null;
    previousRate: number | null;
    previousLabel: string | null;
    billed: MoneyValue;
    collected: MoneyValue;
    averageDaysToPay: number | null;
    medianDaysToPay: number | null;
    paidInvoices: number;
    onTimePercent: number | null;
    windowDays: number;
  };
  forecast: {
    billed: MoneyValue;
    invoiceCount: number;
    collected: MoneyValue;
    stillToCome: MoneyValue;
    overdue: MoneyValue;
    dueByMonthEnd: MoneyValue;
    dueLater: MoneyValue;
    monthEnd: string;
    moneyInThisMonth: MoneyValue;
  };
  overdueNow: MoneyValue;
  dueNow: MoneyValue;
  months: InsightMonth[];
  topDues: { studentId: string; studentName: string; studentCode: string; centreName: string | null; isActive: boolean; due: MoneyValue; overdue: MoneyValue; maxDaysOverdue: number; invoiceCount: number; share: number | null }[];
  topDuesShare: number | null;
  studentsWithDues: number;
  unusual: UnusualActivity;
};

export type HomeInsights = { monthLabel: string; rate: number | null; billed: MoneyValue; collected: MoneyValue; unusualOpen: number; unusualDays: number };

export type ActivityIcon = "payment" | "invoice" | "expense" | "cancel" | "dayclose" | "link" | "insight" | "settings";
export type ActivityType = "ALL" | "PAYMENTS" | "INVOICES" | "EXPENSES" | "SETTINGS" | "CANCELLATIONS";

export type ActivityItem = {
  id: string;
  at: string | null;
  actorName: string;
  actorId: string | null;
  entityType: string;
  action: string;
  reason: string | null;
  count: number;
  text: string;
  href: string | null;
  icon: ActivityIcon;
  amount: string | null;
};

export type ActivityPage = { type: ActivityType; personId: string | null; items: ActivityItem[]; nextBefore: string | null; people: { userId: string; name: string }[] };

export async function getPaymentsInsights(days?: number): Promise<PaymentsInsights> {
  const { data } = await api.get<PaymentsInsights>("/admin/payments/insights", { params: days ? { days } : {} });
  return data;
}

export async function getUnusualActivity(days?: number): Promise<UnusualActivity> {
  const { data } = await api.get<UnusualActivity>("/admin/payments/insights/unusual", { params: days ? { days } : {} });
  return data;
}

export async function getInsightSettings(): Promise<InsightSettings> {
  const { data } = await api.get<InsightSettings>("/admin/payments/insights/settings");
  return data;
}

export async function updateInsightSettings(payload: { discountAmount?: string; discountPercent?: string; cancellationsPerDay?: string; backdatedDays?: string }): Promise<InsightSettings> {
  const { data } = await api.put<InsightSettings>("/admin/payments/insights/settings", payload);
  return data;
}

export async function markUnusualReviewed(key: string, note?: string | null): Promise<{ key: string; reviewed: UnusualItem["reviewed"] }> {
  const { data } = await api.post("/admin/payments/insights/reviews", { key, note: note || null });
  return data;
}

export async function undoUnusualReviewed(key: string): Promise<{ key: string; reviewed: null }> {
  const { data } = await api.post("/admin/payments/insights/reviews/undo", { key });
  return data;
}

export async function getPaymentsActivity(params: { type?: ActivityType; person?: string | null; before?: string | null; limit?: number }): Promise<ActivityPage> {
  const { data } = await api.get<ActivityPage>("/admin/payments/activity", { params: CleanParams({ type: params.type, person: params.person ?? undefined, before: params.before ?? undefined, limit: params.limit ? String(params.limit) : undefined }) });
  return data;
}

export async function downloadStatementPdf(studentId: string): Promise<Blob> {
  const { data } = await api.get(`/admin/payments/students/${encodeURIComponent(studentId)}/statement/pdf`, { responseType: "blob" });
  return data;
}
