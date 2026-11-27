# Erdős #1063 第四轮独立对抗性 QA

日期：2026-07-20（Asia/Hong_Kong）

判定：**PASS_INTERNAL**。

当前版本的线性指数候选定理

\[
n_k\le L_k\exp(-k/32000)
\]

内部推导通过。高阶 Bonferroni–CRT 引理、四类素数赋值、整数性、最终常数和
\(L_k^{1-1/64000}\) 推论均未发现符号或量词漏洞。

审计过程中曾发现旧版第 7 节把坏密度上界误用为实际收益/成本比的上界。作者
随后把该节降级为“按最坏包络预付费用”的保守设计规则，并明确否认任何严格
barrier。当前哈希版本已消除过称；该节从未被主定理调用。

本判定只确认内部数学推导，不构成文献优先权审查、Lean 形式化或同行评审。

## 1. 奇阶 Bonferroni 的方向

固定 \(t\in U_T=\{1,\ldots,T\}\)，设它落入恰好 \(M\) 个坏事件。对奇数
\(\ell\)，

\[
\sum_{j=0}^{\ell}(-1)^j\binom Mj
=
\begin{cases}
1,&M=0,\\
-\binom{M-1}{\ell},&M\ge1.
\end{cases}
\]

所以逐点有

\[
\mathbf 1_{\{M=0\}}
\ge
\sum_{j=0}^{\ell}(-1)^j\binom Mj.
\]

求和后确为

\[
G(T)\ge\sum_{j=0}^{\ell}(-1)^jI_j(T).
\]

奇阶截断是“无坏事件”计数的下界，方向正确。

对概率为 \(\delta_p\) 的独立 Bernoulli 模型，真实无事件指标与奇阶部分和
之差为

\[
\binom{M-1}{\ell}\le\binom M{\ell+1}.
\]

取期望后得到

\[
\sum_{j=0}^{\ell}(-1)^je_j(\delta)
\ge \rho-e_{\ell+1}(\delta),
\qquad
\rho=\prod_p(1-\delta_p).
\]

因此报告的余项方向正确，不依赖 \(e_j\) 的单调性。

当 \(0\le\delta_p\le1/2\) 时，
\(\log(1-\delta_p)\ge-2\delta_p\)，故 \(\rho\ge e^{-2\alpha}\)。
令 \(m=\ell+1\)；由 \(m>8(\alpha+1)\)，

\[
e_m(\delta)
\le\frac{\alpha^m}{m!}
\le\left(\frac{e\alpha}{m}\right)^m
\le(e/8)^m
\le e^{-m}
\le\frac12e^{-2\alpha}.
\]

其中 \(e/8\le e^{-1}\)，且
\(m-2\alpha>6\alpha+8>\log2\)。所以独立模型主项至少为
\(\frac12e^{-2\alpha}\)，没有隐藏的概率极限交换。

## 2. CRT 每个交集和累积误差

对非空 \(S\)，每个坐标组

\[
(a_p)_{p\in S}\in\prod_{p\in S}\Omega_p
\]

由 CRT 给出模
\(d_S=\prod_{p\in S}p\) 的唯一剩余类。不同坐标组若给出同一类，逐个模
\(p\) 约化会恢复相同坐标，故恰有

\[
c_S=\prod_{p\in S}c_p
\]

个不同 CRT 类。

任意一个模 \(d_S\) 的类在 \([1,T]\) 中的点数与 \(T/d_S\) 相差至多 1。
逐类求和并用三角不等式得

\[
\left|N_S(T)-T\prod_{p\in S}\frac{c_p}{p}\right|\le c_S.
\]

误差中确实没有 \(P/d_S\)、\(d_S\) 或全部剩余类数的附加因子。再对所有
\(|S|=j\) 求和，

\[
|I_j(T)-Te_j(\delta)|\le e_j(c).
\]

代入带交错符号的部分和时采用每阶最坏误差，严格得到

\[
G(T)\ge
T\sum_{j=0}^{\ell}(-1)^je_j(\delta)
-\sum_{j=1}^{\ell}e_j(c).
\]

不同模数可以具有相同整数值 \(c_p\)；这不会造成事件或 CRT 坐标重复。

## 3. \(\ell\)、\(T\)、取整和 \(C\) 边界

非空情形 \(C=\sum c_p\ge1\)，并且

\[
e_j(c)\le C^j,\qquad
\sum_{j=1}^{\ell}e_j(c)\le\ell C^\ell.
\]

令

\[
X_0=4e^{2\alpha}\ell C^\ell,\qquad T=\lceil X_0\rceil.
\]

则

\[
\frac T2e^{-2\alpha}\ge2\ell C^\ell,
\]

所以 \(G(T)\ge\ell C^\ell>0\)。又因 \(X_0\ge4\)，
\(\lceil X_0\rceil\le2X_0\)，于是

\[
\log T\le\log8+2\alpha+\log\ell+\ell\log C.
\]

取整方向无误。

若全部坏事件为空，直接取 \(t=1\)；若部分为空，应先删除它们并按非空事件数
理解 \(\ell\le R\)。主应用中 \(c_p=2p-k\ge1\)，不触及此边界。

## 4. 固定比例素数带

置 \(\eta=1/1000,\ x=k/2\)。固定比例区间的素数定理给充分大 \(x\) 时

\[
\pi((1+\eta)x)-\pi(x)
\ge\frac{\eta x}{2\log x}.
\]

所以

\[
R=\left\lfloor\frac{\eta x}{4\log x}\right\rfloor
\]

枚素数可以选出；充分大时

\[
\frac{\eta x}{8\log x}\le R\le\frac{\eta x}{4\log x}.
\]

所选 \(p\) 满足

\[
\frac k2<p\le(1+\eta)\frac k2<k.
\]

故 \(p^2>k-1\)、\(p\nmid k\)，并在
\(L_k=\operatorname{lcm}(1,\ldots,k-1)\) 中恰出现一次。因此
\(P\mid L_k\)，且

\[
A=\frac{kL_k}{P}
\]

模每个所选 \(p\) 都是单位。

允许条件 \(tA\bmod p<k-p\) 有 \(k-p\) 个剩余类，所以坏类数恰为

\[
c_p=p-(k-p)=2p-k.
\]

于是

\[
1\le c_p\le2\eta x,\qquad
\delta_p\le2\eta,
\]

\[
\alpha\le\frac{\eta^2x}{2\log x},\qquad
C\le\frac{\eta^2x^2}{2\log x}<x^2.
\]

最小奇整数的取整给

\[
\ell<8(\alpha+1)+2
\le\frac{4\eta^2x}{\log x}+10.
\]

结合 \(R\) 的下界，

\[
\frac{\ell}{R}
\le32\eta+\frac{80\log x}{\eta x}
=\frac4{125}+o(1)<1.
\]

所以 \(\ell\le R\) 最终成立。

由 \(\log C\le2\log x\)，

\[
\begin{aligned}
\log t
&\le\log8+2\alpha+\log\ell+\ell\log C\\
&\le8\eta^2x+\frac{\eta^2x}{\log x}+O(\log x)\\
&\le10\eta^2x
\end{aligned}
\]

对充分大 \(x\) 成立。隐藏的 \(O(\log x)\) 只改变阈值，不改变线性常数。

## 5. 四类素数的 \(p\)-进覆盖

置

\[
n=tA=\frac{tkL_k}{P}.
\]

### 5.1 被删除素数

固定 \(p\in\mathcal P\)，令
\(r=n\bmod p=tA\bmod p\)。条件 \(r<k-p\) 说明分子块中恰有两个
\(p\)-倍数，其下标为

\[
r,\qquad r+p.
\]

确有 \(r+p\le k-1\)，而 \(r+2p>k\)。因 \(p^2>k\)，至多一项被
\(p^2\) 整除。若最大赋值为 \(M\)，分子总赋值为 \(M+1\)，减去
\(v_p(k!)=1\) 后

\[
v_p\binom nk=M.
\]

所以每个目标项中的全部 \(p\)-因子均保留。这里允许 \(r=0\)，即允许
\(t\equiv0\pmod p\)；证明没有暗中要求 \(t\) 是单位。

### 5.2 未删除且不整除 \(k\)

若 \(q\le k,\ q\nmid k,\ q\notin\mathcal P\)，则每个 \(q^j\le k\)
实际满足 \(q^j\le k-1\) 并整除 \(n\)。分子块中的 \(q^j\)-倍数比分母
\(k!\) 中净多一个。对 \(q^j>k\)，分母没有该层，长度 \(k\) 的块中至多
命中一次；若目标 \(n-i\) 含该层，它就是唯一命中。因此

\[
v_q\binom nk\ge v_q(n-i)
\]

对所有 \(i\) 成立。

### 5.3 整除 \(k\)

若 \(q\mid k\)，写 \(s=v_q(k)\)，令
\(e=v_q(L_k)\)、\(v=v_q(n)\)。这种 \(q\) 未被删除，故

\[
v\ge s+e>e\ge v_q(i)\qquad(1\le i<k),
\]

并有 \(v_q(n-i)=v_q(i)\)。逐 \(q^j\) 层计数给

\[
v_q\binom nk=v-s.
\]

对 \(i\ge1\)，\(v-s\ge e\ge v_q(i)\)；对 \(i=0\)，\(v-s<v\)，
所以 \(n\) 不整除二项式。对 \(j>v\)，
\(n\bmod q^j\) 是至少为 \(q^v\ge q^{e+1}\ge k\) 的正倍数，不会命中
\(0\le i<k\)。

### 5.4 大于 \(k\)

若 \(q>k\)，则 \(v_q(k!)=0\)，分子单项中的全部 \(q\)-因子保留。

四类穷尽所有素数。每个 \(i\ge1\) 的全部素因子被覆盖，而任取
\(q\mid k\) 即证明 \(i=0\) 失败。因此

\[
\{0\le i<k:n-i\nmid\binom nk\}=\{0\}.
\]

## 6. \(n\ge2k\)、最终常数和幂次推论

由

\[
\log P
\le R\log((1+\eta)x)
\le\frac{\eta x}{2},
\]

以及 \(\log L_k=\psi(k-1)\sim2x\)，充分大时

\[
\log(L_k/P)\ge(1-\eta/2)x>\log2.
\]

\(L_k/P\) 是整数且大于 2；结合 \(t\ge1\)，得到 \(n\ge2k\)。

另一方面，每个所选 \(p>x\)，故

\[
\log P\ge R\log x\ge\frac{\eta x}{8}.
\]

又有 \(\log k\le\eta x/32\) 最终成立。因此

\[
\log\frac n{L_k}
\le10\eta^2x+\frac{\eta x}{32}-\frac{\eta x}{8}.
\]

因为 \(\eta<1/320\)，右端不超过

\[
-\frac{\eta x}{16}
=-\frac{\eta k}{32}
=-\frac{k}{32000}.
\]

精确净节省为

\[
\frac1{8000}-\frac1{100000}-\frac1{32000}
=\frac{67}{800000}
>\frac1{16000}.
\]

最终负号和 \(x=k/2\) 的换算均正确。

充分大时 \(\log L_k\le2k\)，所以

\[
e^{-k/32000}\le L_k^{-1/64000}
\]

并推出 \(n_k\le L_k^{1-1/64000}\)。

## 7. 任意深度的一次删除

对 \(p<k,\ p\nmid k\)，令 \(p^e\le k-1<p^{e+1}\)，并写

\[
r=k\bmod p^e,\qquad
a=\left\lceil\frac r{p^{e-1}}\right\rceil.
\]

删除 \(L_k\) 中一份 \(p\) 后，令
\(U=(kL_k/p)/p^{e-1}\)。它模 \(p\) 是单位。条件
\(z=tU\bmod p<a\) 给

\[
n\bmod p^e=p^{e-1}z<r,
\]

而 \(j<e\) 时 \(n\bmod p^j=0<k\bmod p^j\)。所以前 \(e\) 层各净多
一份 \(p\)。因 \(p^{e+1}>k\)，更高层在长度 \(k\) 的块中至多命中一次；
若最大赋值为 \(M\)，总净赋值为 \(e+(M-e)=M\)。

允许 \(z=0,\ldots,a-1\) 共 \(a\) 类，坏类恰有 \(p-a\) 个；\(a=p\)
时坏类为空。该结构引理通过。

## 8. 修订后的多深度设计规则

当前第 7 节明确写成：

- \(c/p\ll e m y^{\theta-1}\) 只是坏密度上包络；
- 式 (50) 只是在“每枚素数一律按最坏包络预付费用”规则下的账面比率；
- 上包络不能给实际收益/实际成本的上界；
- \(c=0\) 的高深度素数可能存在；
- 不声称严格方法 barrier，也不排除高深度改善。

这些限定修复了初版的方向问题。当前报告和 JSON 均把它归为保守设计规则，
且主定理不依赖这一节，因此不再构成阻断项。

## 9. 独立小型反例搜索

没有调用作者核心审计函数，另行完成两项轻量单线程检查：

1. 对模数 \(3,5,7\) 的全部 2,835 组非空坏类系统（各坏密度不超过
   \(1/2\)）和 \(1\le T\le30\)，逐交集重新计数。共检查 170,100 次
   一阶/三阶奇截断；CRT 端点误差、真实好点数下界和独立模型余项全部通过。
2. 对 \(5\le k\le80\)、所有 \(k/2<p<k\) 的素数和全部允许
   \(t\bmod p\)，独立检查 5,271 个被删素数赋值实例；另对 65 个小实例
   直接计算二项式并验证失败集为 \(\{0\}\)。未发现反例。

这些有限检查只用于主动证伪，不替代上述全称证明。

## 10. 是否闭合原题

[Erdős Problems #1063](https://www.erdosproblems.com/1063) 在
2026-07-20 仍标为 OPEN，题面是开放式的“Estimate \(n_k\)”。本候选只给出
显著加强的上界，没有匹配下界或正确渐近阶，因此不闭合官网原题。
主报告的 full_solution_claim = none 正确。

该上界确实蕴含 \(n_k=o(kL_k)\)，所以会解决本地 Formal Conjectures 中较弱
的 better_upper 子命题；这不等于解决开放式官网问题，也尚未形式化为 Lean。

## 11. 审计边界

- headline 只使用固定比例区间的素数定理及 \(\psi(k-1)\sim k\)，不依赖
  BHP 或 Runbo Li；
- 第三轮 BHP 窗口的 \((\log k)^2\) 改善不是 headline 所需；
- 没有完成 MathSciNet、zbMATH 或引用链优先权检索；
- 有限检查通过不构成全称证明。

## 12. 被审计文件 SHA-256

- results/1063.md：
  0781caa4fed40e49182968077f46ed4ac856b0332a8ae1a4e3430a49d8242822
- results/1063.json：
  837b3c99bb6b761482a1bdfaa9dcf9dd79b626c94ea74e5f36edaed7845a54d7
- work/1063/audit_bonferroni_and_padic_deletion.py：
  b89f1053a076036d8bc7264836074f387d120a8baab275c135750f97029275a4
- work/1063/bonferroni_padic_audit.json：
  4eb928111c85b33c97c4b468f3c6345a5307362fae3545d55c7a2cf8cfa89acd
- work/1063/verify_asymptotic_constants.py：
  3a99703cd0b2785ec7f2979370be23f93c8de7e2ce64021751343d3b2c898749
- work/1063/asymptotic_constants.json：
  f89ebf7eb2a0640b1709540c95d8882a3755e6de29f8aca8e1c9cd501b25978b
