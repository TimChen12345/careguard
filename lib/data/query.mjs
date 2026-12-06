// Shared request builder; browser requests are handled by the authenticated API.
export class Query {
  constructor(table, execute) { this.spec = { table, filters: [], orders: [] }; this.execute = execute }
  select(columns = '*') { this.spec.columns = columns; return this }
  eq(field, value) { this.spec.filters.push([field, '=', value]); return this }
  gte(field, value) { this.spec.filters.push([field, '>=', value]); return this }
  lt(field, value) { this.spec.filters.push([field, '<', value]); return this }
  order(field, { ascending = true } = {}) { this.spec.orders.push([field, ascending]); return this }
  limit(value) { this.spec.limit = value; return this }
  range(from, to) { this.spec.offset = from; this.spec.limit = to - from + 1; return this }
  maybeSingle() { this.spec.single = true; return this }
  then(resolve, reject) { return this.execute(this.spec).then(resolve, reject) }
}
