package com.example;

public enum Shape {
    CIRCLE, SQUARE
}

record Point(int x, int y) {
    void m() { }
}

interface Drawable {
    void draw();
}
