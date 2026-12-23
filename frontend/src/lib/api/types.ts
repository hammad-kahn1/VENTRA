/**
 * Shapes returned by the VENTRA API. Decimal amounts and quantities are sent as
 * strings so they are never rounded in transit; totals are computed by the API.
 */

export type Decimal = string;

export interface Customer {
  id: string;
  name: string;
  contact_person: string | null;
  email: string | null;
  phone: string | null;
  billing_address: string | null;
  shipping_address: string | null;
  tax_id: string | null;
  registration_number: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Supplier {
  id: string;
  name: string;
  contact_person: string | null;
  email: string | null;
  phone: string | null;
  address: string | null;
  tax_id: string | null;
  registration_number: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export type ProductType = "inventory" | "non_inventory" | "service";

export interface Product {
  id: string;
  sku: string;
  name: string;
  description: string | null;
  category_id: string | null;
  unit_id: string;
  product_type: ProductType;
  is_active: boolean;
  tracks_inventory: boolean;
  reorder_level: Decimal | null;
  created_at: string;
  updated_at: string;
}

export interface ProductCategory {
  id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Unit {
  id: string;
  code: string;
  name: string;
  symbol: string | null;
  description: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface InventoryBalance {
  product_id: string;
  sku: string;
  product_name: string;
  quantity: Decimal;
  updated_at: string;
}

export interface InventoryTransaction {
  id: string;
  product_id: string;
  actor_id: string | null;
  sales_order_id: string | null;
  transaction_type: "stock_in" | "stock_out";
  quantity: Decimal;
  transaction_date: string;
  reference: string | null;
  notes: string | null;
  created_at: string;
}

export type QuotationStatus = "draft" | "sent" | "accepted" | "rejected" | "expired";
export type SalesOrderStatus = "pending" | "confirmed" | "cancelled" | "completed";

export interface SalesLine {
  line_number: number;
  product_id: string;
  quantity: Decimal;
  unit_price: Decimal;
  line_total: Decimal;
}

export interface Quotation {
  id: string;
  quote_number: string;
  customer_id: string;
  status: QuotationStatus;
  valid_until: string | null;
  notes: string | null;
  total_amount: Decimal;
  lines: SalesLine[];
  created_at: string;
  updated_at: string;
}

export interface SalesOrder {
  id: string;
  order_number: string;
  quotation_id: string;
  customer_id: string;
  status: SalesOrderStatus;
  total_amount: Decimal;
  lines: SalesLine[];
  created_at: string;
  updated_at: string;
}

export type DocumentStatus = "draft" | "issued" | "partially_paid" | "paid" | "cancelled";

export interface InvoiceLine {
  line_number: number;
  product_id: string;
  sku: string;
  product_name: string;
  description: string | null;
  quantity: Decimal;
  unit_price: Decimal;
  line_total: Decimal;
}

export interface Invoice {
  id: string;
  invoice_number: string;
  sales_order_id: string;
  customer_id: string;
  status: DocumentStatus;
  invoice_date: string;
  due_date: string;
  total_amount: Decimal;
  amount_paid: Decimal;
  outstanding_amount: Decimal;
  lines: InvoiceLine[];
  created_at: string;
  updated_at: string;
}

export interface Payment {
  id: string;
  invoice_id: string;
  amount: Decimal;
  payment_date: string;
  reference: string | null;
  created_at: string;
}

export type PurchaseOrderStatus =
  | "draft"
  | "submitted"
  | "approved"
  | "partially_received"
  | "received"
  | "cancelled";

export interface PurchaseOrderLine {
  id: string;
  line_number: number;
  product_id: string;
  quantity_ordered: Decimal;
  quantity_received: Decimal;
  unit_cost: Decimal;
  line_total: Decimal;
}

export interface PurchaseOrder {
  id: string;
  order_number: string;
  supplier_id: string;
  status: PurchaseOrderStatus;
  order_date: string;
  expected_date: string | null;
  notes: string | null;
  total_amount: Decimal;
  submitted_at: string | null;
  approved_at: string | null;
  cancelled_at: string | null;
  lines: PurchaseOrderLine[];
  created_at: string;
  updated_at: string;
}

export interface GoodsReceipt {
  id: string;
  receipt_number: string;
  purchase_order_id: string;
  actor_id: string | null;
  received_at: string;
  reference: string | null;
  notes: string | null;
  lines: { id: string; purchase_order_line_id: string; inventory_transaction_id: string; quantity: Decimal }[];
  created_at: string;
}

export interface SupplierBillLine {
  line_number: number;
  description: string;
  quantity: Decimal;
  unit_price: Decimal;
  line_total: Decimal;
}

export interface SupplierBill {
  id: string;
  bill_number: string;
  supplier_id: string;
  purchase_order_id: string | null;
  goods_receipt_id: string | null;
  supplier_invoice_reference: string | null;
  status: DocumentStatus;
  bill_date: string;
  due_date: string;
  total_amount: Decimal;
  amount_paid: Decimal;
  outstanding_amount: Decimal;
  lines: SupplierBillLine[];
  created_at: string;
  updated_at: string;
}

export interface SupplierPayment {
  id: string;
  bill_id: string;
  amount: Decimal;
  payment_date: string;
  reference: string | null;
  created_at: string;
}

export interface UserAccount {
  id: string;
  email: string;
  full_name: string | null;
  job_title: string | null;
  phone: string | null;
  is_active: boolean;
  role_names: string[];
  created_at: string;
}

export interface Role {
  id: string;
  name: string;
  description: string | null;
  permission_codes: string[];
}

export interface PermissionDefinition {
  id: string;
  code: string;
  description: string | null;
}

export interface AuditLogEntry {
  id: string;
  actor_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  occurred_at: string;
  metadata: Record<string, unknown>;
}

export interface CompanyProfile {
  id: number;
  company_name: string;
  legal_name: string | null;
  registration_number: string | null;
  tax_id: string | null;
  email: string | null;
  phone: string | null;
  website: string | null;
  business_address: string | null;
  created_at: string;
  updated_at: string;
}

export interface Department {
  id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  employee_count: number;
  created_at: string;
  updated_at: string;
}

export type EmploymentType = "full_time" | "part_time" | "contractor" | "intern";
export type EmployeeStatus = "active" | "on_leave" | "terminated";

export interface Employee {
  id: string;
  employee_number: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  job_title: string | null;
  department_id: string | null;
  user_id: string | null;
  employment_type: EmploymentType;
  status: EmployeeStatus;
  hire_date: string;
  termination_date: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export type LeaveType = "annual" | "sick" | "unpaid" | "parental" | "other";
export type LeaveStatus = "pending" | "approved" | "rejected" | "cancelled";

export interface LeaveRequest {
  id: string;
  employee_id: string;
  leave_type: LeaveType;
  start_date: string;
  end_date: string;
  days: Decimal;
  reason: string | null;
  status: LeaveStatus;
  requested_by: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  created_at: string;
  updated_at: string;
}

export type ProjectStatus = "planned" | "active" | "on_hold" | "completed" | "cancelled";
export type TaskStatus = "todo" | "in_progress" | "done";
export type TaskPriority = "low" | "medium" | "high";

export interface Project {
  id: string;
  code: string;
  name: string;
  description: string | null;
  customer_id: string | null;
  manager_id: string | null;
  status: ProjectStatus;
  start_date: string | null;
  due_date: string | null;
  budget: Decimal | null;
  task_count: number;
  completed_task_count: number;
  created_at: string;
  updated_at: string;
}

export interface ProjectTask {
  id: string;
  project_id: string;
  title: string;
  description: string | null;
  status: TaskStatus;
  priority: TaskPriority;
  assignee_id: string | null;
  due_date: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface MyTask extends ProjectTask {
  project_code: string;
  project_name: string;
  project_status: ProjectStatus;
}

// --- Reports -----------------------------------------------------------------

export interface SalesReport {
  start_date: string | null;
  end_date: string | null;
  revenue: Decimal;
  fulfilled_orders: number;
  invoice_total: Decimal;
  invoice_count: number;
  by_date: {
    date: string;
    fulfilled_order_count: number;
    fulfilled_order_revenue: Decimal;
    invoice_count: number;
    invoice_total: Decimal;
  }[];
}

export interface PurchasesReport {
  start_date: string | null;
  end_date: string | null;
  purchase_order_count: number;
  purchase_order_total: Decimal;
  supplier_bill_count: number;
  supplier_bill_total: Decimal;
  by_date: {
    date: string;
    purchase_order_count: number;
    purchase_order_total: Decimal;
    supplier_bill_count: number;
    supplier_bill_total: Decimal;
  }[];
}

export interface BalanceReport {
  start_date: string | null;
  end_date: string | null;
  document_count: number;
  invoiced: Decimal;
  paid: Decimal;
  outstanding: Decimal;
  overdue: Decimal;
}

export interface InventoryReport {
  start_date: string | null;
  end_date: string | null;
  total_products: number;
  low_stock_products: number;
  out_of_stock_products: number;
  stock_items: {
    product_id: string;
    sku: string;
    name: string;
    unit_code: string;
    quantity: Decimal;
    reorder_level: Decimal | null;
    is_low_stock: boolean;
  }[];
  movements: {
    product_id: string;
    sku: string;
    name: string;
    unit_code: string;
    stock_in_quantity: Decimal;
    stock_out_quantity: Decimal;
    stock_in_count: number;
    stock_out_count: number;
  }[];
}

export interface DashboardReport {
  start_date: string | null;
  end_date: string | null;
  sales_revenue: Decimal;
  fulfilled_orders: number;
  invoice_total: Decimal;
  purchase_order_total: Decimal;
  supplier_bill_total: Decimal;
  receivables_outstanding: Decimal;
  receivables_overdue: Decimal;
  payables_outstanding: Decimal;
  payables_overdue: Decimal;
  tracked_products: number;
  low_stock_products: number;
  out_of_stock_products: number;
}
