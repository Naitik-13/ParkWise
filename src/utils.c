#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "parkwise.h"

/* Removes leading and trailing whitespace characters in-place. */
void trim_whitespace(char *str) {
    int len;
    int start = 0;
    int i;

    if (str == NULL) {
        return;
    }

    while (str[start] != '\0' && isspace((unsigned char)str[start])) {
        start++;
    }

    if (start > 0) {
        i = 0;
        while (str[start + i] != '\0') {
            str[i] = str[start + i];
            i++;
        }
        str[i] = '\0';
    }

    len = (int)strlen(str);
    while (len > 0 && isspace((unsigned char)str[len - 1])) {
        str[len - 1] = '\0';
        len--;
    }
}

/* Converts every character in a string to uppercase in-place. */
void to_upper_str(char *str) {
    int i;

    if (str == NULL) {
        return;
    }

    for (i = 0; str[i] != '\0'; i++) {
        str[i] = (char)toupper((unsigned char)str[i]);
    }
}

/* Safely reads one line from stdin. Returns 1 on success, 0 on EOF. */
int read_line(const char *prompt, char *buffer, int size) {
    int len;
    int ch;

    if (prompt != NULL) {
        printf("%s", prompt);
        fflush(stdout);
    }

    if (fgets(buffer, size, stdin) == NULL) {
        return 0;
    }

    len = (int)strlen(buffer);
    if (len > 0 && buffer[len - 1] == '\n') {
        buffer[len - 1] = '\0';
    } else {
        /* Discard remaining characters if input exceeded buffer size */
        while ((ch = getchar()) != '\n' && ch != EOF) {
            /* discard */
        }
    }

    trim_whitespace(buffer);
    return 1;
}

/* Reads an integer strictly within [min_val, max_val]. Rejects junk input. */
int read_int_in_range(const char *prompt, int min_val, int max_val, int *out_val) {
    char line[MAX_LINE_LEN];
    char *endptr;
    long value;

    while (1) {
        if (!read_line(prompt, line, (int)sizeof(line))) {
            return 0;
        }

        if (line[0] == '\0') {
            printf("  [Error] Input cannot be empty. Enter a number (%d-%d).\n",
                   min_val, max_val);
            continue;
        }

        value = strtol(line, &endptr, 10);
        if (*endptr != '\0') {
            printf("  [Error] Invalid number. Please enter digits only.\n");
            continue;
        }

        if (value < min_val || value > max_val) {
            printf("  [Error] Please enter a value between %d and %d.\n",
                   min_val, max_val);
            continue;
        }

        *out_val = (int)value;
        return 1;
    }
}

/* Reads non-empty text without the '|' file delimiter. */
int read_safe_text(const char *prompt, char *buffer, int size) {
    while (1) {
        if (!read_line(prompt, buffer, size)) {
            return 0;
        }

        if (buffer[0] == '\0') {
            printf("  [Error] This field cannot be empty.\n");
            continue;
        }

        if (strchr(buffer, '|') != NULL) {
            printf("  [Error] The '|' character is not allowed.\n");
            continue;
        }

        return 1;
    }
}

/* Reads and validates a vehicle registration number, normalized to uppercase. */
int read_reg_number(const char *prompt, char *buffer, int size) {
    int i;
    int len;
    int valid;

    while (1) {
        if (!read_line(prompt, buffer, size)) {
            return 0;
        }

        to_upper_str(buffer);
        len = (int)strlen(buffer);

        if (len < 4) {
            printf("  [Error] Registration number must be at least 4 characters (e.g., MH12AB1234).\n");
            continue;
        }

        valid = 1;
        for (i = 0; i < len; i++) {
            unsigned char c = (unsigned char)buffer[i];
            if (!isalnum(c) && c != '-') {
                valid = 0;
                break;
            }
        }

        if (!valid) {
            printf("  [Error] Use only letters, digits, or '-' (no spaces).\n");
            continue;
        }

        return 1;
    }
}

/* Formats Unix epoch seconds into "YYYY-MM-DD HH:MM". */
void format_timestamp(long epoch_sec, char *buffer, int size) {
    time_t raw_time = (time_t)epoch_sec;
    struct tm *time_info = localtime(&raw_time);

    if (time_info == NULL) {
        strncpy(buffer, "UNKNOWN", (size_t)(size - 1));
        buffer[size - 1] = '\0';
        return;
    }

    strftime(buffer, (size_t)size, "%Y-%m-%d %H:%M", time_info);
}

/* Waits for the user to press Enter before redisplaying the menu. */
void press_enter_to_continue(void) {
    char dummy[16];
    read_line("\nPress Enter to continue...", dummy, (int)sizeof(dummy));
}
