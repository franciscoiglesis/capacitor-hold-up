# Electrical model

## What the load sees

At time zero the input supply disappears. The capacitor alone feeds a prescribed current sink and, optionally, a parallel bleeder resistor.

```text
            r (ESR)
      +------/\/\-----+----------+  VL
      |               |          |
     ---              R          ↓ I(t)
   C ---  VC          |          |
      |               |          |
      +---------------+----------+  0 V
```

$V_C$ is the internal capacitor voltage, $V_L$ the load voltage, $C$ the capacitance, $r$ the equivalent series resistance (ESR) and $R$ the bleeder resistance. The ESR carries both the load and bleeder currents. Kirchhoff's current and voltage laws give

$$
-C\frac{dV_C}{dt} = I + \frac{V_L}{R}, \qquad V_C - V_L = r\left(I+\frac{V_L}{R}\right).
$$

Eliminating $V_L$ yields

$$
V_L=\frac{V_C-rI}{1+r/R}, \qquad
C\frac{dV_C}{dt}=-\frac{V_C+IR}{R+r}.
$$

The initial voltage is $V_C(0)$ before the instantaneous series drop. The cutoff $V_{\min}$ applies at the load. The corresponding internal voltage threshold for a given current is

$$
U(I) = V_{\min}+r(I+V_{\min}/R).
$$

A load step changes $V_L$ immediately while $V_C$ remains continuous. For example, a capacitor at 4 V with 1 Ω ESR and a 3 Ω bleeder starts at exactly 3 V at the load even with no external current. A 3 V cutoff gives zero hold-up time.

## Discharge over a constant interval

Starting at internal voltage $V_0$, define $\tau=C(R+r)$. For duration $d$,

$$
V_C(d)=(V_0+IR)e^{-d/\tau}-IR.
$$

If $V_0>U(I)$, the time to cutoff is

$$
t=\tau \log\left(1+\frac{V_0-U(I)}{U(I)+IR}\right).
$$

The implementation uses `expm1` and `log1p` for small changes. Without a bleeder, use $V_C(d)=V_0-Id/C$ and $t=C(V_0-U(I))/I$. If current is also zero, there is no discharge. For a constant current the time is proportional to capacitance, so divide the target time by the time for one farad to size directly.

The first $V_L\le V_{\min}$ ends an estimate. The simulation includes the horizon. At a switching edge, check the outgoing interval through its endpoint, then check the incoming current for an instantaneous drop. Tiny numerical ties are treated as equality. The reported terminal voltages use the current responsible for the event.

## Periodic loads

A pulse replaces the base current for width $w$ in every period $P$. Offset $o$ defines starts at $o+kP$ for integer $k$, including negative $k$. If $o+w>P$, the capacitor is already supplying the previous pulse at time zero. Only discharge after time zero counts. A full-width pulse is a constant load.

The form reports duty cycle $D=w/P$ and the mean external load over a complete period,

$$
\bar{I}=(1-D)I_{\mathrm{base}}+D I_{\mathrm{pulse}}.
$$

The bleeder draws an additional $V_L(t)/R$. The calculation applies the actual current in each interval, including its instantaneous ESR drop. A short observation window may have a different mean from a complete period.

### Configured phase

One period comprises at most three constant intervals. Each maps voltage by $V'=aV+b$. Compose the intervals to calculate one period's map. For $n$ periods the result is

$$
V_n=a^nV_0+b\frac{1-a^n}{1-a}.
$$

With no bleeder, $a=1$ and the result is $V_0+nb$. With a bleeder, compute the geometric sum using `expm1`. At the same phase in successive periods the voltage decreases until cutoff. Binary search therefore locates the first period that can contain a crossing. Solve the intervals in that period analytically, truncating the last interval at the requested horizon.

### Worst case over all alignments

Let $H$ be the greater current and $h$ its duration per period. The minimum load voltage at a given elapsed time occurs with the high interval ending at that time, evaluated on its high-current side.

To see why, express the contribution of past current to the voltage loss as

$$
\frac{R}{C(R+r)}\int_0^t I(t-u)e^{-u/\tau}\,du .
$$

Here $u$ is the age of the current sample. The weight is greatest for the most recent samples. Looking backwards, every full period contains exactly $h$ of high current. Placing it first in each backwards period maximizes its weighted contribution. The remaining partial period also gets as much recent high current as possible. The same placement maximizes instantaneous ESR sag. Without a bleeder, the weight is constant and the placement remains optimal.

The minimum-voltage envelope decreases or stays flat. Search full periods ending with high current. For the remaining prefix, compare the voltage at the end of its high-current portion against $U(H)$. If it reaches cutoff, solve for the time within that portion. Otherwise, check the whole prefix and invert the high interval to solve for the older low-current portion if needed. This order finds the earliest cutoff even when zero current follows a pulse and the voltage stays at the threshold. It also handles a pulse with lower current than the base.

The plot uses one limiting phase for the whole trace. The envelope itself can combine different alignments at different times.

## Reading a discharge

Time queries evaluate the internal voltage from the complete periods and the remaining fraction of the selected period. The current at a switch is the incoming level. When an outgoing interval triggers cutoff, the terminal reading retains the level that caused it. If the two load voltages differ, the inspector shows both in chronological order.

For a requested voltage $v$, search for the earliest instant in the displayed interval with $V_L\le v$ or $V_C\le v$. If the selected voltage is already at or below the threshold at power loss, the answer is zero. The load search substitutes $v$ for the cutoff in $U(I)$. The capacitor search uses $v$ directly as the internal threshold. Both keep the original capacitance, phase and time limit. This matters when the load voltage recovers after a pulse and crosses the same threshold multiple times. A downward step may skip the requested value entirely.

For example, start at 3.3 V with 4,700 µF, 1 Ω ESR, a 2.6 V cutoff and no bleeder. Use a 10 mA base and a 120 mA total for 5 ms every 50 ms, with zero offset. At 50 ms, $V_L$ drops from about 3.0666 V to 2.9566 V. The first load reading at or below 3 V is therefore at **50 ms**. The internal capacitor voltage reaches 3 V at **53 ms**.

## Inverse sizing and limits

For fixed current history, increasing $C$ slows discharge while the instantaneous ESR step remains unchanged. A full-duration peak load supplies a conservative upper bound. Bisect between zero and that bound, using the forward solver to verify each candidate. Return the feasible side once the relative bracket is at most $10^{-9}$. Stop with an explicit error if the search cannot resolve an answer within 128 iterations.

The target must be reached before any earlier brownout. Equality at the target is acceptable for continuous discharge. An instantaneous drop below cutoff at the target fails. Sizing requires positive initial headroom for every current applied through the target. With no charge drawn, the minimum is zero if that headroom exists. Hardware needs margin above the theoretical result.

Timing boundaries use decimal splitting and floating-point voltage calculations. The solver treats differences at machine precision as ties. Display rounding can also make the final voltage look equal to cutoff while it remains slightly above it. Use **End** to inspect the last calculated point. A request exceeding $2^{52}$ cycles or the available numerical range can fail explicitly. The graph preserves voltage extrema per display bin and does not determine solver accuracy.

## Worked pulse example

Consider 4 V initially, a 3 V cutoff, 0.5 Ω ESR, a 10 mA base and a 100 mA pulse lasting 2 ms every 10 ms. The target is 11 ms with no bleeder.

- At 5 ms offset the rail draws 290 µC by the target. The base-current threshold is 3.005 V. The resulting 291.46 µF also survives the earlier pulse.
- At 9 ms offset, power loss occurs during a pulse. There are 3 ms of high current and 8 ms of base current. The total charge is 380 µC. The high-current threshold is 3.05 V, so the minimum is 380 µC / 0.95 V = **400 µF**.

The [README](../README.md) includes both commands and the physical limitations of these estimates.
