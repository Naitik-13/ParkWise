#include <stdio.h>
#include <string.h>

#include "parkwise.h"

/* Classroom demo credentials. In production systems, passwords must be hashed. */
#define ADMIN_USERNAME "admin"
#define ADMIN_PASSWORD "park123"

/* Prompts for admin login up to MAX_LOGIN_ATTEMPTS times. Returns 1 on success. */
int admin_login(void) {
    char username[MAX_NAME_LEN];
    char password[MAX_NAME_LEN];
    int attempt;

    printf("==================================================\n");
    printf("   PARKWISE - SMART CAR PARKING MANAGEMENT SYSTEM \n");
    printf("==================================================\n");
    printf("  Default Demo Credentials: %s / %s\n", ADMIN_USERNAME, ADMIN_PASSWORD);
    printf("--------------------------------------------------\n");

    for (attempt = 1; attempt <= MAX_LOGIN_ATTEMPTS; attempt++) {
        printf("\nLogin Attempt %d of %d\n", attempt, MAX_LOGIN_ATTEMPTS);

        if (!read_line("  Username: ", username, (int)sizeof(username))) {
            return 0;
        }
        if (!read_line("  Password: ", password, (int)sizeof(password))) {
            return 0;
        }

        if (strcmp(username, ADMIN_USERNAME) == 0 &&
            strcmp(password, ADMIN_PASSWORD) == 0) {
            printf("\n  [Success] Welcome, %s!\n", username);
            return 1;
        }

        printf("  [Error] Invalid username or password.\n");
    }

    printf("\n  [Locked] Too many failed attempts. Exiting ParkWise.\n");
    return 0;
}
