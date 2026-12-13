import {push as send} from "./bridge";
import boot, {Base, type Shape} from "@lib";
class Derived extends Base implements Shape {}
export function Screen() {
  send(); boot(); new Derived();
  Shape();
  return <b/>;
}
