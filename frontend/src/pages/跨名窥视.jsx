import React, { useEffect, useState } from "react";
import { get, post } from "../api.js";

const 对端 = "ns-peer-04";

export default function 跨名窥视() {
  const [规则, set规则] = useState(null);
  const [账, set账] = useState(null);
  const [验, set验] = useState(null);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    set规则(await get("/04/规则"));
    set账(await get(`/04/对端账?名空间键=${对端}`));
    set验(await get("/04/载界验"));
  };
  useEffect(() => { load().catch((e) => setErr(String(e))); }, []);

  const 动作 = async (fn, 成功) => {
    setErr(""); setMsg("");
    try { await fn(); await load(); if (成功) setMsg(成功); }
    catch (e) { setErr(String(e)); }
  };
  const 装 = (夹具) => 动作(() => post("/04/演示/夹具", { 夹具 }), `已装载 ${夹具}`);
  const 共享 = () => 动作(() => post("/04/shared", { 挂载号: "mnt-local-04", 对端名空间键: 对端 }), "shared 成功");
  const 卸 = () => 动作(() => post("/04/mnt/mnt-local-04/umount"), "已卸本挂");
  const 切 = (政策) => 动作(() => post("/04/规则/版本", { 落账政策: 政策 }), `规则切至 ${政策}`);

  return (
    <div className="牌">
      <h2>跨名空间窥视 · 04</h2>
      <p>夹具锁 peer-view-row；物化档 shared 后对端行数 +1，推导档行数不变只给推导清单。</p>
      {err && <p className="bad">{err}</p>}
      {msg && <p className="ok">{msg}</p>}

      <div className="行">
        <button onClick={() => 装("row-plus-one")}>装 row-plus-one 夹具</button>
        <button onClick={() => 装("derive-zero")}>装 derive-zero 夹具</button>
      </div>

      {规则 && (
        <div className="格网">
          <div className="格"><span className="静">peek_rule_ver</span><b>{规则.peek_rule_ver}</b></div>
          <div className="格"><span className="静">落账政策</span><b>{规则.落账政策}</b></div>
          {账 && <div className="格"><span className="静">对端账行数（探针）</span><b>{账.行数}</b></div>}
          {账 && <div className="格"><span className="静">推导可见数</span><b>{账.推导可见数}</b></div>}
          {账 && <div className="格"><span className="静">含忙点列</span><b>{String(账.含忙点列)}</b></div>}
        </div>
      )}

      <div className="行">
        <button className="主钮" onClick={共享}>本端 shared 到对端</button>
        <button onClick={卸}>卸本挂（同票删行/撤关系）</button>
        <button onClick={() => 切("row")}>切物化 row</button>
        <button onClick={() => 切("derive")}>切推导 derive</button>
      </div>

      {账 && (
        <table className="表">
          <thead><tr><th>本端挂载号</th><th>对端名空间</th><th>目标</th><th>valid</th><th>规则版本</th></tr></thead>
          <tbody>
            {账.行.map((r, i) => (
              <tr key={i}>
                <td className="path">{r.本端挂载号}</td>
                <td className="path">{r.对端名空间键}</td>
                <td className="path">{r.目标路径}</td>
                <td>{r.valid}</td>
                <td>{r.peek_rule_ver}</td>
              </tr>
            ))}
            {账.行.length === 0 && <tr><td colSpan="5" className="静">对端账无可见行</td></tr>}
          </tbody>
        </table>
      )}

      {验 && (
        <p className={验.valid ? "ok" : "bad"}>
          载界验 {验.valid ? "通过" : "未过"} · 物化落行 {验.物化落行数} · 有效关系 {验.有效关系数}
          {验.issues.length > 0 && ` · ${验.issues.join("；")}`}
        </p>
      )}
    </div>
  );
}
