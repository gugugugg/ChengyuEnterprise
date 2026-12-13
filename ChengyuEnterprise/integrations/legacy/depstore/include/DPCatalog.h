#ifndef DP_CATALOG_H
#define DP_CATALOG_H

struct dp_column {
    const char *key;
    int offset;
    int width;
    char kind;
};

struct dp_heading {
    const char *key;
    const char *caption;
    const char *paper;
};

struct dp_contract {
    const char *code;
    const char *title;
    int commission;
    int hold;
    int delay;
    int released;
    int minimum;
};

struct dp_region {
    const char *area;
    const char *store;
    const char *title;
    int starts;
    const char *contract;
    int minutes;
};

#define DP_COUNT(table) (sizeof(table) / sizeof(*(table)))
#endif
