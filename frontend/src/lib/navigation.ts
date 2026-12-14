import {
  Activity, BarChart3, Boxes, Building2, ClipboardList, FileText, Handshake,
  LayoutDashboard, Package, Settings, ShoppingCart, Siren,
} from "lucide-react";

export const dashboard = { slug: "", label: "Dashboard", icon: LayoutDashboard };

export const navigationGroups = [
  {
    label: "Operations",
    items: [
      { slug: "suppliers", label: "Suppliers", icon: Building2, description: "Review supplier records and relationships.", empty: "Connect a supplier data source to populate this workspace." },
      { slug: "products", label: "Products", icon: Package, description: "Browse the product catalog and item details.", empty: "Product records will be available after catalog intake is configured." },
      { slug: "inventory", label: "Inventory", icon: Boxes, description: "Review stock availability across locations.", empty: "Connect an inventory source to view stock levels." },
      { slug: "orders", label: "Orders", icon: ClipboardList, description: "Review order details and track fulfilment.", empty: "Connect an order source to populate this workspace." },
      { slug: "disruptions", label: "Disruptions", icon: Siren, description: "Review disruptions and their potential operational impact.", empty: "Disruption records will appear after case intake is configured." },
    ],
  },
  {
    label: "Intelligence",
    items: [
      { slug: "agent-activity", label: "Agent Activity", icon: Activity, description: "Review agent activity and workflow history.", empty: "Activity becomes available when agent workflows are implemented." },
      { slug: "documents", label: "Documents", icon: FileText, description: "Find clauses and review cited answers.", empty: "Index a document to begin." },
      { slug: "procurement", label: "Procurement", icon: ShoppingCart, description: "Review procurement requests and sourcing decisions.", empty: "Procurement data is awaiting integration." },
      { slug: "negotiations", label: "Negotiations", icon: Handshake, description: "Review supplier negotiations and their outcomes.", empty: "Negotiation records are awaiting integration." },
      { slug: "analytics", label: "Analytics", icon: BarChart3, description: "Monitor stock, open orders and workflow decisions.", empty: "No matching records." },
      { slug: "reports", label: "Reports", icon: FileText, description: "Search and export operational records.", empty: "No matching records." },
    ],
  },
  {
    label: "Workspace",
    items: [
      { slug: "settings", label: "Settings", icon: Settings, description: "Review workspace configuration.", empty: "Configure the backend URL through the frontend environment. The Dashboard shows the current connection." },
    ],
  },
];

export const sections = navigationGroups.flatMap((group) => group.items);
export const getSection = (slug: string) => sections.find((item) => item.slug === slug);
