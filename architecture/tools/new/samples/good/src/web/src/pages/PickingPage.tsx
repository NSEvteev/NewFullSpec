// @ts-nocheck — код проверочной карты: его не собирают и не запускают, на его строки ведут ссылки «Код:»
import { useEffect, useState } from "react";

const PICKS = "/api/v1/picks";

export default function PickingPage() {
  const [picks, setPicks] = useState([]);
  const [error, setError] = useState("");

  async function load() {
    const resp = await fetch(`${PICKS}?status=new`);
    if (!resp.ok) return setError(await resp.text());
    setPicks(await resp.json());
  }

  async function markPicked(id: string) {
    const resp = await fetch(`${PICKS}/${id}/done`, { method: "POST" });
    if (!resp.ok) return setError(await resp.text());
    await load();
  }

  useEffect(() => { load(); }, []);
  const row = (p) => <li key={p.id}>Заказ {p.order_id}: {p.items} — {p.qty} шт., {p.weight} г <button onClick={() => markPicked(p.id)}>Собрано</button></li>;
  return <div><ul>{picks.map(row)}</ul><p>{error}</p></div>;
}
