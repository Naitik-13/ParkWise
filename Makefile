CC = gcc
CFLAGS = -std=c99 -Wall -Wextra -Wpedantic -Werror -Iinclude
SRC = src/main.c src/auth.c src/parking.c src/storage.c src/report.c src/utils.c
TARGET = parkwise.exe

all: $(TARGET)

$(TARGET): $(SRC) include/parkwise.h
	$(CC) $(CFLAGS) $(SRC) -o $(TARGET)

clean:
	rm -f $(TARGET)
