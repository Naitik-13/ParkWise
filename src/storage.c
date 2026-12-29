#include <stdio.h>
#include <string.h>

#ifdef _WIN32
#include <direct.h>
#else
#include <sys/stat.h>
#endif

#include "parkwise.h"

/* Creates the data directory if it does not already exist. */
void ensure_data_dir(void) {
#ifdef _WIN32
    _mkdir(DATA_DIR);
#else
    mkdir(DATA_DIR, 0755);
#endif
}

/* Sets all 20 slots to empty with valid 1-based slot numbers. */
void init_default_slots(ParkingSlot slots[TOTAL_SLOTS]) {
    int i;

    for (i = 0; i < TOTAL_SLOTS; i++) {
        slots[i].slot_no = i + 1;
        slots[i].is_occupied = 0;
        slots[i].ticket_id = 0;
        slots[i].reg_no[0] = '\0';
        slots[i].owner_name[0] = '\0';
        if (i < CAR_SLOTS) {
            strncpy(slots[i].vehicle_type, "CAR", MAX_TYPE_LEN - 1);
        } else {
            strncpy(slots[i].vehicle_type, "BIKE", MAX_TYPE_LEN - 1);
        }
        slots[i].vehicle_type[MAX_TYPE_LEN - 1] = '\0';
        slots[i].entry_time = 0;
    }
}

/* Loads active parked vehicles from SLOTS_FILE. Returns 1 on success, 0 on error. */
int load_slots(ParkingSlot slots[TOTAL_SLOTS]) {
    FILE *fp;
    char line[MAX_LINE_LEN];
    int ticket_id;
    int slot_no;
    char type[MAX_TYPE_LEN];
    char reg[MAX_REG_LEN];
    char owner[MAX_NAME_LEN];
    long entry_time;
    int parsed;
    int idx;

    init_default_slots(slots);

    fp = fopen(SLOTS_FILE, "r");
    if (fp == NULL) {
        /* First run: create an empty slots file for visibility */
        return save_slots(slots);
    }

    while (fgets(line, (int)sizeof(line), fp) != NULL) {
        trim_whitespace(line);
        if (line[0] == '\0' || line[0] == '#') {
            continue;
        }

        parsed = sscanf(line, "%d|%d|%9[^|]|%19[^|]|%39[^|]|%ld",
                        &ticket_id, &slot_no, type, reg, owner, &entry_time);
        if (parsed != 6) {
            continue;
        }

        if (slot_no < 1 || slot_no > TOTAL_SLOTS) {
            continue;
        }

        idx = slot_no - 1;
        if (slots[idx].is_occupied) {
            continue;
        }

        slots[idx].is_occupied = 1;
        slots[idx].ticket_id = ticket_id;
        strncpy(slots[idx].vehicle_type, type, MAX_TYPE_LEN - 1);
        slots[idx].vehicle_type[MAX_TYPE_LEN - 1] = '\0';
        strncpy(slots[idx].reg_no, reg, MAX_REG_LEN - 1);
        slots[idx].reg_no[MAX_REG_LEN - 1] = '\0';
        strncpy(slots[idx].owner_name, owner, MAX_NAME_LEN - 1);
        slots[idx].owner_name[MAX_NAME_LEN - 1] = '\0';
        slots[idx].entry_time = entry_time;
    }

    fclose(fp);
    return 1;
}

/* Saves every currently occupied slot to SLOTS_FILE. Returns 1 on success. */
int save_slots(const ParkingSlot slots[TOTAL_SLOTS]) {
    FILE *fp;
    int i;

    ensure_data_dir();
    fp = fopen(SLOTS_FILE, "w");
    if (fp == NULL) {
        printf("  [Error] Could not write to %s.\n", SLOTS_FILE);
        return 0;
    }

    fprintf(fp, "# ticket_id|slot_no|vehicle_type|reg_no|owner_name|entry_time\n");
    for (i = 0; i < TOTAL_SLOTS; i++) {
        if (slots[i].is_occupied) {
            fprintf(fp, "%d|%d|%s|%s|%s|%ld\n",
                    slots[i].ticket_id,
                    slots[i].slot_no,
                    slots[i].vehicle_type,
                    slots[i].reg_no,
                    slots[i].owner_name,
                    slots[i].entry_time);
        }
    }

    fclose(fp);
    return 1;
}

/* Reads the next unique ticket ID from META_FILE. Defaults to INITIAL_TICKET_ID. */
int load_next_ticket_id(void) {
    FILE *fp;
    int next_id = INITIAL_TICKET_ID;

    fp = fopen(META_FILE, "r");
    if (fp == NULL) {
        save_next_ticket_id(next_id);
        return next_id;
    }

    if (fscanf(fp, "%d", &next_id) != 1 || next_id < INITIAL_TICKET_ID) {
        next_id = INITIAL_TICKET_ID;
    }

    fclose(fp);
    return next_id;
}

/* Saves the next ticket ID to META_FILE so ticket numbers never repeat. */
int save_next_ticket_id(int next_id) {
    FILE *fp;

    ensure_data_dir();
    fp = fopen(META_FILE, "w");
    if (fp == NULL) {
        printf("  [Error] Could not write to %s.\n", META_FILE);
        return 0;
    }

    fprintf(fp, "%d\n", next_id);
    fclose(fp);
    return 1;
}

/* Appends one completed checkout record to HISTORY_FILE. Returns 1 on success. */
int append_history_record(const HistoryRecord *rec) {
    FILE *fp;
    int is_new_file = 0;

    ensure_data_dir();
    fp = fopen(HISTORY_FILE, "r");
    if (fp == NULL) {
        is_new_file = 1;
    } else {
        fclose(fp);
    }

    fp = fopen(HISTORY_FILE, "a");
    if (fp == NULL) {
        printf("  [Error] Could not append to %s.\n", HISTORY_FILE);
        return 0;
    }

    if (is_new_file) {
        fprintf(fp, "# ticket_id|slot_no|vehicle_type|reg_no|owner_name|entry_time|exit_time|hours|rate|charge\n");
    }

    fprintf(fp, "%d|%d|%s|%s|%s|%ld|%ld|%d|%d|%d\n",
            rec->ticket_id,
            rec->slot_no,
            rec->vehicle_type,
            rec->reg_no,
            rec->owner_name,
            rec->entry_time,
            rec->exit_time,
            rec->hours,
            rec->rate_per_hour,
            rec->total_charge);

    fclose(fp);
    return 1;
}

/* Reads HISTORY_FILE and aggregates totals for reports. Returns 1 on success. */
int load_history_summary(int *total_checkouts, int *total_revenue,
                         int *car_checkouts, int *bike_checkouts) {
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
    int parsed;

    *total_checkouts = 0;
    *total_revenue = 0;
    *car_checkouts = 0;
    *bike_checkouts = 0;

    fp = fopen(HISTORY_FILE, "r");
    if (fp == NULL) {
        return 1;
    }

    while (fgets(line, (int)sizeof(line), fp) != NULL) {
        trim_whitespace(line);
        if (line[0] == '\0' || line[0] == '#') {
            continue;
        }

        parsed = sscanf(line, "%d|%d|%9[^|]|%19[^|]|%39[^|]|%ld|%ld|%d|%d|%d",
                        &ticket_id, &slot_no, type, reg, owner,
                        &entry_time, &exit_time, &hours, &rate, &charge);
        if (parsed != 10) {
            continue;
        }

        (*total_checkouts)++;
        *total_revenue += charge;
        if (strcmp(type, "CAR") == 0) {
            (*car_checkouts)++;
        } else if (strcmp(type, "BIKE") == 0) {
            (*bike_checkouts)++;
        }
    }

    fclose(fp);
    return 1;
}
