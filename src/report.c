#include <stdio.h>
#include <string.h>
#include <time.h>

#include "parkwise.h"

/* Reads HISTORY_FILE and prints every completed parking transaction. */
void display_parking_history(void) {
    FILE *fp;
    char line[MAX_LINE_LEN];
    int ticket_id;
    int slot_no;
    char type[MAX_TYPE_LEN];
    char reg[MAX_REG_LEN];
    char owner[MAX_NAME_LEN];
    long entry_time;
    long exit_time;
    int hours;
    int rate;
    int charge;
    int count = 0;
    int total_revenue = 0;
    char exit_buf[32];

    printf("\n================ PARKING HISTORY =================\n");
    fp = fopen(HISTORY_FILE, "r");
    if (fp == NULL) {
        printf("  (No parking history recorded yet.)\n");
        printf("==================================================\n");
        return;
    }

    printf("%-8s %-5s %-5s %-12s %-15s %-4s %-7s %-16s\n",
           "Ticket", "Slot", "Type", "Reg No", "Owner", "Hrs", "Charge", "Exit Time");
    printf("------------------------------------------------------------------------------\n");

    while (fgets(line, (int)sizeof(line), fp) != NULL) {
        trim_whitespace(line);
        if (line[0] == '\0' || line[0] == '#') {
            continue;
        }

        if (sscanf(line, "%d|%d|%9[^|]|%19[^|]|%39[^|]|%ld|%ld|%d|%d|%d",
                   &ticket_id, &slot_no, type, reg, owner,
                   &entry_time, &exit_time, &hours, &rate, &charge) != 10) {
            continue;
        }

        format_timestamp(exit_time, exit_buf, (int)sizeof(exit_buf));
        printf("PW-%-5d %-5d %-5s %-12s %-15.15s %-4d Rs.%-4d %-16s\n",
               ticket_id, slot_no, type, reg, owner, hours, charge, exit_buf);
        count++;
        total_revenue += charge;
    }

    fclose(fp);

    if (count == 0) {
        printf("  (No completed checkouts found.)\n");
    } else {
        printf("------------------------------------------------------------------------------\n");
        printf("Total Completed Checkouts : %d\n", count);
        printf("Total Revenue Collected   : Rs. %d\n", total_revenue);
    }
    printf("==================================================\n");
}

/* Prints occupancy and revenue report on screen and saves it to REPORT_FILE. */
void generate_occupancy_report(const ParkingSlot slots[TOTAL_SLOTS]) {
    int i;
    int car_occ = 0;
    int bike_occ = 0;
    int total_occ;
    int total_free;
    double occ_pct;
    double car_pct;
    double bike_pct;
    int hist_total = 0;
    int hist_revenue = 0;
    int hist_cars = 0;
    int hist_bikes = 0;
    char now_buf[32];
    FILE *fp;

    for (i = 0; i < TOTAL_SLOTS; i++) {
        if (slots[i].is_occupied) {
            if (i < CAR_SLOTS) {
                car_occ++;
            } else {
                bike_occ++;
            }
        }
    }

    total_occ = car_occ + bike_occ;
    total_free = TOTAL_SLOTS - total_occ;
    occ_pct = ((double)total_occ / (double)TOTAL_SLOTS) * 100.0;
    car_pct = ((double)car_occ / (double)CAR_SLOTS) * 100.0;
    bike_pct = ((double)bike_occ / (double)BIKE_SLOTS) * 100.0;

    load_history_summary(&hist_total, &hist_revenue, &hist_cars, &hist_bikes);
    format_timestamp((long)time(NULL), now_buf, (int)sizeof(now_buf));

    printf("\n=========== PARKWISE OCCUPANCY REPORT ============\n");
    printf("Generated On          : %s\n", now_buf);
    printf("--------------------------------------------------\n");
    printf("Total Capacity        : %d slots\n", TOTAL_SLOTS);
    printf("Currently Occupied    : %d slots (%.1f%%)\n", total_occ, occ_pct);
    printf("Currently Available   : %d slots\n", total_free);
    printf("--------------------------------------------------\n");
    printf("CAR Zone              : %d / %d occupied (%.1f%%)\n",
           car_occ, CAR_SLOTS, car_pct);
    printf("BIKE Zone             : %d / %d occupied (%.1f%%)\n",
           bike_occ, BIKE_SLOTS, bike_pct);
    printf("--------------------------------------------------\n");
    printf("Completed Checkouts   : %d (Cars: %d | Bikes: %d)\n",
           hist_total, hist_cars, hist_bikes);
    printf("Total Revenue Earned  : Rs. %d\n", hist_revenue);
    printf("==================================================\n");

    ensure_data_dir();
    fp = fopen(REPORT_FILE, "w");
    if (fp == NULL) {
        printf("  [Warning] Could not save report to %s.\n", REPORT_FILE);
        return;
    }

    fprintf(fp, "PARKWISE OCCUPANCY REPORT\n");
    fprintf(fp, "Generated On          : %s\n", now_buf);
    fprintf(fp, "--------------------------------------------------\n");
    fprintf(fp, "Total Capacity        : %d slots\n", TOTAL_SLOTS);
    fprintf(fp, "Currently Occupied    : %d slots (%.1f%%)\n", total_occ, occ_pct);
    fprintf(fp, "Currently Available   : %d slots\n", total_free);
    fprintf(fp, "CAR Zone              : %d / %d occupied (%.1f%%)\n",
            car_occ, CAR_SLOTS, car_pct);
    fprintf(fp, "BIKE Zone             : %d / %d occupied (%.1f%%)\n",
            bike_occ, BIKE_SLOTS, bike_pct);
    fprintf(fp, "Completed Checkouts   : %d (Cars: %d | Bikes: %d)\n",
            hist_total, hist_cars, hist_bikes);
    fprintf(fp, "Total Revenue Earned  : Rs. %d\n", hist_revenue);
    fclose(fp);

    printf("  [Saved] Report exported to %s\n", REPORT_FILE);
}
