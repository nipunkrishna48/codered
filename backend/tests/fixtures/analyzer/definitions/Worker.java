package com.example;

public class Worker implements Runnable {
    public static final int MAX = 3;
    private String name;
    int[] values;

    protected Worker() { }

    public Worker(String name) {
        this.name = name;
        String local = name;
    }

    public int count(int x) {
        int y = x;
        return y;
    }

    public long count(String s) { return 0; }

    public void run() { }

    static class Inner {
        void m() { }
    }

    interface Callback {
        void onDone(long id);
    }
}
