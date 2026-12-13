package app;
import core.Tools;
import core.Task;
import static core.Tools.done;
class Runner extends Tools implements Task {
    Runner() { super(1); }
    void start(Tools worker, Object unknown) {
        Tools.emit(1);
        Tools.emit("fixture");
        Tools.choose(null);
        new Tools(2);
        done();
        worker.tick();
        super.tick();
    }
}
