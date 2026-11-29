import React, { useEffect, useState } from "react";
import { get, post } from "../api.js";

const 甲挂 = "mnt-jia-22";
const 乙挂 = "mnt-yi-22";
const 乙端 = "ns-yi-22";

const 态色 = (v) =>
  v === "亮" || v === "有效" || v === "券在手" || v === "已接管"
    ? "ok"
    : v === "灭"
    ? "静"
    : "bad";

function 取条(证明, 挂载号) {
  return (证明 || []).find((e) => e.挂载号 === 挂载号) || null;
}

function 挂卡({ 标题, 条 }) {
  return (
    <div className="格">
      <span className="静">{标题}</span>
      {条 ? (
        <>
          <b className="path">{条.挂载号}</b>
          <p className="静">名空间 {条.名空间} · 对端 {条.对端键}</p>
          <p className="静">
            快照摘要 <span className="path">{条.快照摘要 || "（无）"}</span>
          </p>
          <p className="静">
            共享态 <b>{条.传播}</b> · 券有无{" "}
            <b className={条.券有无 ? "ok" : "bad"}>{String(条.券有无)}</b> · 券态{" "}
            <b className={态色(条.券态 === "有效" ? "有效" : 条.券态)}>{条.券态}</b>
          </p>
          <p className="静">
            通道态 <b className={态色(条.通道态)}>{条.通道态}</b> · 缺口{" "}
            <b className={条.缺口 ? "bad" : "静"}>{String(条.缺口)}</b> · 核对位{" "}
            <b className={态色(条.核对位 === "券已消化·接管成立" ? "已接管" : 条.核对位)}>
              {条.核对位}
            </b>
          </p>
        </>
      ) : (
        <p className="静">无接管现场（先装匣并共享）</p>
      )}
    </div>
  );
}

export default function 页窥视接管() {
  const [现场, set现场] = useState(null);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const reload = () =>
    get("/22/核证")
      .then(set现场)
      .catch((e) => setErr(String(e.message || e)));

  useEffect(() => {
    reload();
  }, []);

  const 动作 = async (fn, 成功) => {
    setErr("");
    setMsg("");
    try {
      await fn();
      await reload();
      if (成功) setMsg(成功);
    } catch (e) {
      setErr(String(e.message || e));
      await reload();
    }
  };

  const 装 = (匣) => 动作(() => post("/22/装夹具", { 夹具匣: 匣 }), `已装 ${匣}`);
  const 共享 = (挂载号) =>
    动作(
      () => post("/04/shared", { 挂载号, 对端名空间键: 乙端 }),
      `${挂载号} 已共享，同票领券`
    );
  const 改窥视 = (挂载号, 宣称接管) =>
    动作(
      () =>
        post("/22/改窥视", {
          挂载号,
          目标传播: "private",
          宣称接管,
        }),
      宣称接管 ? "已核券接管" : "已划私有（核券决定通道态）"
    );
  const 取消共享 = (挂载号) =>
    动作(
      () => post("/22/取消共享", { 挂载号, 对端键: 乙端 }),
      "已凭券取消共享"
    );
  const 撕券 = (挂载号) =>
    动作(() => post("/22/撕券", { 挂载号 }), `已撕 ${挂载号} 的券（负例注入）`);

  const 甲 = 现场 ? 取条(现场.证明, 甲挂) : null;
  const 乙 = 现场 ? 取条(现场.证明, 乙挂) : null;

  return (
    <div>
      <div className="牌">
        <h1 className="题">窥视接管核证 · 22</h1>
        <p>
          手臂：缺口通道。共享落成同票领券；共享后再改窥视先核券——有券才可宣称接管，
          无券只许诚实半私有（钉缺口、通道仍亮）。
        </p>
        <p className="静">
          错码：<span className="path">{现场?.错码 || "窥视接管空"}</span> · 券是否在手的布尔
          与核证券有无同向。
        </p>
        {err && <pre className="码 bad">{err}</pre>}
        {msg && <p className="ok">{msg}</p>}
      </div>

      <div className="牌">
        <h3>装匣</h3>
        <div className="行">
          <button onClick={() => 装("接管同票匣")}>装 接管同票匣（正例）</button>
          <button onClick={() => 装("通道缺口匣")}>装 通道缺口匣（负例）</button>
        </div>
        <div className="行">
          <button onClick={() => 共享(甲挂)}>甲挂 共享</button>
          <button onClick={() => 共享(乙挂)}>乙挂 共享</button>
        </div>
        <h3>改窥视 / 取消共享</h3>
        <div className="行">
          <button className="主钮" onClick={() => 改窥视(甲挂, true)}>甲挂 改窥视·宣称接管</button>
          <button onClick={() => 改窥视(甲挂, false)}>甲挂 改窥视·诚实划私有</button>
          <button onClick={() => 取消共享(甲挂)}>甲挂 取消共享</button>
          <button onClick={() => 撕券(甲挂)}>撕甲挂券（负例）</button>
        </div>
        <div className="行">
          <button className="主钮" onClick={() => 改窥视(乙挂, true)}>乙挂 改窥视·宣称接管</button>
          <button onClick={() => 改窥视(乙挂, false)}>乙挂 改窥视·诚实划私有</button>
          <button onClick={() => 取消共享(乙挂)}>乙挂 取消共享</button>
          <button onClick={() => 撕券(乙挂)}>撕乙挂券（负例）</button>
        </div>
      </div>

      <div className="牌">
        <h3>甲挂 | 乙挂 同屏对照</h3>
        <div className="格网">
          <挂卡 标题="甲挂 mnt-jia-22" 条={甲} />
          <挂卡 标题="乙挂 mnt-yi-22" 条={乙} />
        </div>
      </div>

      <div className="牌">
        <h3>核证口〔22〕</h3>
        <p className={现场?.valid ? "ok" : "bad"}>
          {现场?.valid ? "核证通过" : "核证未过"}
          {现场?.issues?.length ? ` · ${现场.issues.join("；")}` : ""}
        </p>
        <table className="表">
          <thead>
            <tr>
              <th>挂载号</th>
              <th>名空间</th>
              <th>对端键</th>
              <th>快照摘要</th>
              <th>券有无</th>
              <th>券态</th>
              <th>通道态</th>
              <th>缺口</th>
              <th>核对位</th>
            </tr>
          </thead>
          <tbody>
            {(现场?.证明 || []).map((e, i) => (
              <tr key={i}>
                <td className="path">{e.挂载号}</td>
                <td className="path">{e.名空间}</td>
                <td className="path">{e.对端键}</td>
                <td className="path">{e.快照摘要 || "—"}</td>
                <td className={e.券有无 ? "ok" : "bad"}>{String(e.券有无)}</td>
                <td>{e.券态}</td>
                <td className={态色(e.通道态)}>{e.通道态}</td>
                <td className={e.缺口 ? "bad" : "静"}>{String(e.缺口)}</td>
                <td>{e.核对位}</td>
              </tr>
            ))}
            {(!现场?.证明 || 现场.证明.length === 0) && (
              <tr>
                <td colSpan="9" className="静">
                  （空）先装匣再共享
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <details>
          <summary className="静">原始 JSON</summary>
          <pre className="码">{现场 ? JSON.stringify(现场, null, 2) : "（空）"}</pre>
        </details>
      </div>
    </div>
  );
}
