// Money helpers shared by the UI (TPVA-99). Moved out of services/mockData.js so
// production code no longer imports the mock data module.

/** Round a VND amount to the nearest 100,000; null/blank/non-numeric stays null. */
export function roundVnd100k(v) {
  if (v == null || v === '') return null
  const n = Number(v)
  if (!Number.isFinite(n)) return null
  const sign = n < 0 ? -1 : 1
  const abs = Math.abs(n)
  const base = Math.floor(abs / 100000) * 100000
  const rem = abs - base
  return sign * (rem >= 50000 ? base + 100000 : base)
}

/** Label shown instead of an amount of 0 VND, including small prices rounded down to 0. */
export const FREE_LABEL = 'Free'

/** "Free" for 0, otherwise "1,200,000 VND". */
export function vndText(amount) {
  return Number(amount) === 0 ? FREE_LABEL : `${Number(amount).toLocaleString('en-US')} VND`
}

export const fmtMoney = (v) => {
  const rounded = roundVnd100k(v)
  return rounded == null ? 'Unverified' : vndText(rounded)
}

/** Sum the known cost lines of a plan; null lines are listed as missing, never counted as 0. */
export function knownTotal(plan) {
  if (!plan?.costs) return { total: 0, missing: [] }
  const vals = Object.values(plan.costs)
  return {
    total: vals.filter((v) => v != null).reduce((a, b) => a + b, 0),
    missing: Object.keys(plan.costs).filter((k) => plan.costs[k] == null),
  }
}
