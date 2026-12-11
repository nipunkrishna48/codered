package demo;
import a.b.Job;
import static a.b.Util.*;
@Marker
class Worker {
    @meta.Label(value="private-fixture-value", enabled=true)
    void send(@Input int x) { run(x); service.run(new Job(2)); }
    void send(String x) { service.run(x); }
    Worker() { this(1); }
    Worker(int n) { super(); }
}
