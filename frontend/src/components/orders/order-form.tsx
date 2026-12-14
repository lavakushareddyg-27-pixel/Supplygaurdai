import { useState } from "react";
import { RecordPicker } from "@/components/catalog/dialog";
import { useCatalog } from "@/components/catalog/use-catalog";
import type { Results } from "@/lib/catalog";
import { money, type Line, type Order, type OrderDetail } from "@/lib/orders";

const today = () => new Date().toISOString().slice(0,10);

export function HeaderFields({ order, scheduleOnly }: { order?: Order; scheduleOnly?: boolean }) {
  const [changeSupplier, setChangeSupplier] = useState(!order);
  return <>
    {!scheduleOnly && <>
      <label>Order number<input name="order_number" defaultValue={order?.order_number} required maxLength={60}/></label>
      {changeSupplier ? <RecordPicker resource="suppliers" name="supplier_id" label="Supplier"/> : <div className="po-field">
        <span>Supplier</span><strong>{order?.supplier}</strong>
        <button type="button" className="cat-secondary" onClick={() => setChangeSupplier(true)}>Change supplier</button>
      </div>}
      <div className="cat-pair">
        <label>Order date<input type="date" name="ordered_on" defaultValue={order?.ordered_on ?? today()} max={today()} required/></label>
        <label>Currency<input name="currency" defaultValue={order?.currency ?? "USD"} pattern="[a-zA-Z]{3}" required maxLength={3}/></label>
      </div>
    </>}
    <div className="cat-pair">
      <label>Expected delivery<input type="date" name="expected_delivery" defaultValue={order?.expected_delivery ?? ""} required/></label>
      <label>Receiving warehouse<input name="warehouse_code" defaultValue={order?.warehouse_code ?? ""} required maxLength={40}/></label>
    </div>
  </>;
}

function QuotePicker({ order, product, line, priced }: {
  order: Order; product: string; line?: Line; priced: (value: string) => void;
}) {
  const params = new URLSearchParams({ supplier_id: String(order.supplier_id), product_id: product,
    status: "active", currency: order.currency, page_size: "100", sort: "quoted_on", direction: "desc" });
  const { data, error, reload } = useCatalog<Results>("quotations?" + params);
  const current = data?.items.some(q => q.id === line?.quotation_id);
  return <>
    <label>Quotation (optional)
      <select name="quotation_id" defaultValue={line?.quotation_id ?? ""} onChange={event => {
        const value = data?.items.find(quote => String(quote.id) === event.target.value)?.unit_price;
        if (value) priced(value);
      }}>
        <option value="">Manual price</option>
        {!!line?.quotation_id && !current && <option value={line.quotation_id}>Current reference #{line.quotation_id}</option>}
        {data?.items.map(quote => <option key={quote.id} value={quote.id}>
          {quote.quote_number} · {money(order.currency, quote.unit_price ?? "")}
        </option>)}
      </select>
    </label>
    {error && <div role="alert" className="cat-error">{error} <button type="button" onClick={reload}>Retry</button></div>}
    {data && data.total > 100 && <small>Showing the 100 most recent active quotes.</small>}
  </>;
}

export function LineFields({ order, line }: { order: Order; line?: Line }) {
  const [product, choose] = useState(line ? String(line.product_id) : "");
  const [price, priced] = useState(line?.unit_price ?? "");
  return <>
    {line ? <p className="po-muted">{line.product_name} · {line.sku}</p> :
      <RecordPicker resource="products" name="product_id" label="Product" onPick={choose}/>}
    {product && <QuotePicker key={product} order={order} product={product} line={line} priced={priced}/>}
    <div className="cat-pair">
      <label>Quantity<input type="number" name="quantity" min="1" max="2147483647" defaultValue={line?.quantity} required/></label>
      <label>Unit price ({order.currency})<input type="number" name="unit_price" min="0.0001" max="99999999.9999"
        step="0.0001" value={price} onChange={e => priced(e.target.value)} required/></label>
    </div>
  </>;
}

export function ReceiptFields({ order }: { order: OrderDetail }) {
  return <>
    <div className="cat-pair">
      <label>Receipt reference<input name="reference" required maxLength={60}/></label>
      <label>Actual delivery date<input name="delivered_on" type="date" defaultValue={today()}
        min={order.ordered_on} max={today()} required/></label>
    </div>
    <p className="po-muted">Receiving warehouse · {order.warehouse_code}. Leave lines blank if they did not arrive.</p>
    {order.items.filter(line => line.quantity > line.received_quantity).map(line =>
      <label key={line.id}>{line.product_name}
        <span className="po-muted">{line.quantity - line.received_quantity} outstanding · {line.sku}</span>
        <input type="number" name={"received_" + line.id} min="1" max={line.quantity - line.received_quantity}
          placeholder="Quantity received"/>
      </label>
    )}
  </>;
}
