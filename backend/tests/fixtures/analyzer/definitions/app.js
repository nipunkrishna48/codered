export function greet(name) { return name; }
export const arrow = (a, b) => { let local = a; return local; };
const namedExpr = function inner(x) { return x; };
const anonFn = function (y) { return y; };
let plain = 3;

export class Widget extends Base {
  count = 2;
  static kind = "w";
  handler = () => { return 1; };
  constructor(name) { this.name = name; }
  async load(id) { return id; }
  static create() { return null; }
  *items() { yield 1; }
  get size() { return 1; }
}

const obj = {
  method(a) { return a; },
  arrowProp: (b) => b,
  plainProp: 4,
};

function outer() {
  function innerFn() { return 1; }
  const innerArrow = () => { return 2; };
  let v = 1;
}

export default function main() { return greet("x"); }
