CC = gcc
UNAME_S := $(shell uname -s)

ifeq ($(UNAME_S),Darwin)
  FUSE_CFLAGS := $(shell pkg-config fuse-t --cflags 2>/dev/null || echo "-I/usr/local/include/fuse-t")
  FUSE_LIBS   := $(shell pkg-config fuse-t --libs 2>/dev/null || echo "-L/usr/local/lib -lfuse-t")
else
  FUSE_CFLAGS := $(shell pkg-config fuse3 --cflags)
  FUSE_LIBS   := $(shell pkg-config fuse3 --libs)
endif

CFLAGS = -Wall -Wextra -g $(FUSE_CFLAGS)
LDFLAGS = $(FUSE_LIBS) -lpthread

SRC_DIR = src
OBJ_DIR = obj

SRCS = $(wildcard $(SRC_DIR)/*.c)
OBJS = $(patsubst $(SRC_DIR)/%.c, $(OBJ_DIR)/%.o, $(SRCS))
TARGET = hauntedfs

all: $(TARGET)

$(TARGET): $(OBJS)
	$(CC) $(CFLAGS) -o $@ $^ $(LDFLAGS)

$(OBJ_DIR)/%.o: $(SRC_DIR)/%.c | $(OBJ_DIR)
	$(CC) $(CFLAGS) -c $< -o $@

$(OBJ_DIR):
	mkdir -p $(OBJ_DIR)

test:
	gcc -Wall -Wextra -fsyntax-only src/spectral.c src/logger.c
	python3 -m pytest tests/test_properties.py -v
	python3 scripts/benchmark_triage.py

clean:
	rm -rf $(OBJ_DIR) $(TARGET)

.PHONY: all test clean
