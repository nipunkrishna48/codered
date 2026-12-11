import type Base from "./types";
import {type Shape as S, make} from "./factory";
@plugin("private-fixture-value")
class Item {
  @service.tag(2)
  build(x: S) { return make(x); }
}
