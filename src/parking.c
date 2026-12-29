#include <stdio.h>
#include <string.h>
#include <time.h>

#include "parkwise.h"

/* Returns hourly rate in INR for the given vehicle type. */
int get_rate_for_type(const char *vehicle_type) {
    if (strcmp(vehicle_type, "BIKE") == 0) {
        return RATE_BIKE_PER_HOUR;
    }
    return RATE_CAR_PER_HOUR;
}

/* Computes total parking charge (minimum 1 hour). */
int calculate_charge(const char *vehicle_type, int hours) {
    int billable_hours = hours;
    if (billable_hours < 1) {
        billable_hours = 1;
    }
    return billable_hours * get_rate_for_type(vehicle_type);
}

/* Finds the nearest free slot index for CAR (0..CAR_SLOTS-1) or BIKE. */
int find_available_slot(const ParkingSlot slots[TOTAL_SLOTS], const char *vehicle_type) {
    int start;
    int end;
    int i;

    if (strcmp(vehicle_type, "CAR") == 0) {
        start = 0;
        end = CAR_SLOTS;
    } else {
        start = CAR_SLOTS;
        end = TOTAL_SLOTS;
    }

    for (i = start; i < end; i++) {
        if (!slots[i].is_occupied) {
            return i;
        }
    }

    return -1;
}

/* Finds an occupied slot index matching reg_no (case-insensitive). Returns -1 if absent. */
int find_vehicle_by_reg(const ParkingSlot slots[TOTAL_SLOTS], const char *reg_no) {
    char query[MAX_REG_LEN];
    int i;

    strncpy(query, reg_no, MAX_REG_LEN - 1);
    query[MAX_REG_LEN - 1] = '\0';
    trim_whitespace(query);
    to_upper_str(query);

    for (i = 0; i < TOTAL_SLOTS; i++) {
        if (slots[i].is_occupied && strcmp(slots[i].reg_no, query) == 0) {
            return i;
        }
    }

    return -1;
}

/* Displays a visual parking lot map showing all 20 slots and summary counts. */
void display_slot_map(const ParkingSlot slots[TOTAL_SLOTS]) {
    int i;
    int car_occ = 0;
    int bike_occ = 0;

    for (i = 0; i < TOTAL_SLOTS; i++) {
        if (slots[i].is_occupied) {
            if (i < CAR_SLOTS) {
                car_occ++;
            } else {
                bike_occ++;
            }
        }
    }

    printf("\n================ PARKING LOT MAP =================\n");
    printf("Legend: [01:FREE] = Available   [01:BUSY] = Occupied\n\n");

    printf("CAR ZONE (Slots 1-%d | Rs.%d/hr):\n  ", CAR_SLOTS, RATE_CAR_PER_HOUR);
    for (i = 0; i < CAR_SLOTS; i++) {
        if (slots[i].is_occupied) {
            printf("[%02d:BUSY] ", slots[i].slot_no);
        } else {
            printf("[%02d:FREE] ", slots[i].slot_no);
        }
        if ((i + 1) % 5 == 0 && i + 1 < CAR_SLOTS) {
            printf("\n  ");
        }
    }

    printf("\n\nBIKE ZONE (Slots %d-%d | Rs.%d/hr):\n  ",
           CAR_SLOTS + 1, TOTAL_SLOTS, RATE_BIKE_PER_HOUR);
    for (i = CAR_SLOTS; i < TOTAL_SLOTS; i++) {
        if (slots[i].is_occupied) {
            printf("[%02d:BUSY] ", slots[i].slot_no);
        } else {
            printf("[%02d:FREE] ", slots[i].slot_no);
        }
    }

    printf("\n--------------------------------------------------\n");
    printf("Total Slots     : %d\n", TOTAL_SLOTS);
    printf("Occupied Slots  : %d  (Cars: %d/%d | Bikes: %d/%d)\n",
           car_occ + bike_occ, car_occ, CAR_SLOTS, bike_occ, BIKE_SLOTS);
    printf("Available Slots : %d  (Cars: %d | Bikes: %d)\n",
           TOTAL_SLOTS - (car_occ + bike_occ),
           CAR_SLOTS - car_occ,
           BIKE_SLOTS - bike_occ);
    printf("==================================================\n");
}

/* Lists every occupied slot in detail and all currently available slot numbers. */
void display_slot_status(const ParkingSlot slots[TOTAL_SLOTS]) {
    int i;
    int occ_count = 0;
    int free_count = 0;
    char time_buf[32];

    printf("\n=========== AVAILABLE & OCCUPIED SLOTS ===========\n");
    printf("OCCUPIED SLOTS:\n");
    printf("%-6s %-8s %-6s %-14s %-18s %-16s\n",
           "Slot", "Ticket", "Type", "Reg No", "Owner", "Entry Time");
    printf("------------------------------------------------------------------------\n");

    for (i = 0; i < TOTAL_SLOTS; i++) {
        if (slots[i].is_occupied) {
            format_timestamp(slots[i].entry_time, time_buf, (int)sizeof(time_buf));
            printf("%-6d PW-%-5d %-6s %-14s %-18.18s %-16s\n",
                   slots[i].slot_no,
                   slots[i].ticket_id,
                   slots[i].vehicle_type,
                   slots[i].reg_no,
                   slots[i].owner_name,
                   time_buf);
            occ_count++;
        }
    }

    if (occ_count == 0) {
        printf("  (No vehicles are currently parked.)\n");
    }

    printf("\nAVAILABLE CAR SLOTS : ");
    for (i = 0; i < CAR_SLOTS; i++) {
        if (!slots[i].is_occupied) {
            printf("%d ", slots[i].slot_no);
            free_count++;
        }
    }
    if (free_count == 0) {
        printf("FULL");
    }

    free_count = 0;
    printf("\nAVAILABLE BIKE SLOTS: ");
    for (i = CAR_SLOTS; i < TOTAL_SLOTS; i++) {
        if (!slots[i].is_occupied) {
            printf("%d ", slots[i].slot_no);
            free_count++;
        }
    }
    if (free_count == 0) {
        printf("FULL");
    }
    printf("\n==================================================\n");
}

/* Prints a formatted parking entry ticket for the given occupied slot. */
void print_ticket(const ParkingSlot *slot) {
    char time_buf[32];

    format_timestamp(slot->entry_time, time_buf, (int)sizeof(time_buf));

    printf("\n+------------------------------------------+\n");
    printf("|         PARKWISE PARKING TICKET          |\n");
    printf("+------------------------------------------+\n");
    printf("| Ticket ID    : PW-%-22d |\n", slot->ticket_id);
    printf("| Slot Number  : %-25d |\n", slot->slot_no);
    printf("| Vehicle Type : %-25s |\n", slot->vehicle_type);
    printf("| Reg Number   : %-25s |\n", slot->reg_no);
    printf("| Owner Name   : %-25.25s |\n", slot->owner_name);
    printf("| Entry Time   : %-25s |\n", time_buf);
    printf("| Hourly Rate  : Rs. %-3d / hr (min 1 hr)   |\n",
           get_rate_for_type(slot->vehicle_type));
    printf("+------------------------------------------+\n");
    printf("|   Please keep this ticket for checkout   |\n");
    printf("+------------------------------------------+\n");
}

/* Parks a new vehicle, assigns a slot, prints its ticket, and saves to disk. */
void park_vehicle(ParkingSlot slots[TOTAL_SLOTS], int *next_ticket_id) {
    int type_choice;
    const char *vehicle_type;
    int slot_idx;
    char reg_no[MAX_REG_LEN];
    char owner_name[MAX_NAME_LEN];

    printf("\n================= PARK A VEHICLE =================\n");
    printf("  1. Car  (Rs. %d/hour)\n", RATE_CAR_PER_HOUR);
    printf("  2. Bike (Rs. %d/hour)\n", RATE_BIKE_PER_HOUR);
    printf("  0. Cancel\n");

    if (!read_int_in_range("Select vehicle type: ", 0, 2, &type_choice) ||
        type_choice == 0) {
        printf("  Parking cancelled.\n");
        return;
    }

    vehicle_type = (type_choice == 1) ? "CAR" : "BIKE";
    slot_idx = find_available_slot(slots, vehicle_type);
    if (slot_idx == -1) {
        printf("  [Full] No %s slots are currently available.\n", vehicle_type);
        return;
    }

    if (!read_reg_number("Enter registration number (e.g., MH12AB1234): ",
                         reg_no, (int)sizeof(reg_no))) {
        return;
    }

    if (find_vehicle_by_reg(slots, reg_no) != -1) {
        printf("  [Error] Vehicle %s is already parked inside!\n", reg_no);
        return;
    }

    if (!read_safe_text("Enter owner name: ", owner_name, (int)sizeof(owner_name))) {
        return;
    }

    slots[slot_idx].is_occupied = 1;
    slots[slot_idx].ticket_id = *next_ticket_id;
    strncpy(slots[slot_idx].vehicle_type, vehicle_type, MAX_TYPE_LEN - 1);
    slots[slot_idx].vehicle_type[MAX_TYPE_LEN - 1] = '\0';
    strncpy(slots[slot_idx].reg_no, reg_no, MAX_REG_LEN - 1);
    slots[slot_idx].reg_no[MAX_REG_LEN - 1] = '\0';
    strncpy(slots[slot_idx].owner_name, owner_name, MAX_NAME_LEN - 1);
    slots[slot_idx].owner_name[MAX_NAME_LEN - 1] = '\0';
    slots[slot_idx].entry_time = (long)time(NULL);

    (*next_ticket_id)++;
    if (save_slots(slots) && save_next_ticket_id(*next_ticket_id)) {
        printf("\n  [Success] Vehicle parked in Slot %d!\n", slots[slot_idx].slot_no);
        print_ticket(&slots[slot_idx]);
    } else {
        printf("\n  [Warning] Vehicle parked in memory, but file save failed.\n");
    }
}

/* Searches for a currently parked vehicle by registration number. */
void search_vehicle(const ParkingSlot slots[TOTAL_SLOTS]) {
    char reg_no[MAX_REG_LEN];
    int idx;
    char time_buf[32];

    printf("\n================= SEARCH VEHICLE =================\n");
    if (!read_reg_number("Enter registration number to search: ",
                         reg_no, (int)sizeof(reg_no))) {
        return;
    }

    idx = find_vehicle_by_reg(slots, reg_no);
    if (idx == -1) {
        printf("  [Not Found] No active vehicle with registration '%s'.\n", reg_no);
        return;
    }

    format_timestamp(slots[idx].entry_time, time_buf, (int)sizeof(time_buf));
    printf("\n  [Found] Vehicle Details:\n");
    printf("  Ticket ID    : PW-%d\n", slots[idx].ticket_id);
    printf("  Slot Number  : %d\n", slots[idx].slot_no);
    printf("  Vehicle Type : %s\n", slots[idx].vehicle_type);
    printf("  Reg Number   : %s\n", slots[idx].reg_no);
    printf("  Owner Name   : %s\n", slots[idx].owner_name);
    printf("  Entry Time   : %s\n", time_buf);
}

/* Reprints the parking ticket for any currently parked vehicle. */
void reprint_ticket(const ParkingSlot slots[TOTAL_SLOTS]) {
    char reg_no[MAX_REG_LEN];
    int idx;

    printf("\n============= VIEW / REPRINT TICKET ==============\n");
    if (!read_reg_number("Enter registration number: ",
                         reg_no, (int)sizeof(reg_no))) {
        return;
    }

    idx = find_vehicle_by_reg(slots, reg_no);
    if (idx == -1) {
        printf("  [Not Found] No active vehicle with registration '%s'.\n", reg_no);
        return;
    }

    print_ticket(&slots[idx]);
}

/* Checks out a vehicle, calculates charges, archives to history, and frees slot. */
void checkout_vehicle(ParkingSlot slots[TOTAL_SLOTS]) {
    char reg_no[MAX_REG_LEN];
    int idx;
    int bill_mode;
    long exit_time;
    long elapsed_sec;
    int hours;
    int rate;
    int total_charge;
    char entry_buf[32];
    char exit_buf[32];
    HistoryRecord rec;

    printf("\n============ CHECKOUT / REMOVE VEHICLE ===========\n");
    if (!read_reg_number("Enter registration number to checkout: ",
                         reg_no, (int)sizeof(reg_no))) {
        return;
    }

    idx = find_vehicle_by_reg(slots, reg_no);
    if (idx == -1) {
        printf("  [Not Found] Vehicle '%s' is not currently parked.\n", reg_no);
        return;
    }

    exit_time = (long)time(NULL);
    printf("\nBilling Mode:\n");
    printf("  1. Automatic (from real entry time, rounded up, min 1 hr)\n");
    printf("  2. Manual hours (for testing / viva demo)\n");
    printf("  0. Cancel checkout\n");

    if (!read_int_in_range("Select option: ", 0, 2, &bill_mode) ||
        bill_mode == 0) {
        printf("  Checkout cancelled.\n");
        return;
    }

    if (bill_mode == 1) {
        elapsed_sec = exit_time - slots[idx].entry_time;
        if (elapsed_sec <= 0) {
            hours = 1;
        } else {
            /* Ceiling division: any partial hour is billed as a full hour */
            hours = (int)((elapsed_sec + 3599) / 3600);
        }
    } else {
        if (!read_int_in_range("Enter parked hours (1-720): ",
                               1, MAX_MANUAL_HOURS, &hours)) {
            return;
        }
    }

    rate = get_rate_for_type(slots[idx].vehicle_type);
    total_charge = calculate_charge(slots[idx].vehicle_type, hours);

    rec.ticket_id = slots[idx].ticket_id;
    rec.slot_no = slots[idx].slot_no;
    strncpy(rec.vehicle_type, slots[idx].vehicle_type, MAX_TYPE_LEN - 1);
    rec.vehicle_type[MAX_TYPE_LEN - 1] = '\0';
    strncpy(rec.reg_no, slots[idx].reg_no, MAX_REG_LEN - 1);
    rec.reg_no[MAX_REG_LEN - 1] = '\0';
    strncpy(rec.owner_name, slots[idx].owner_name, MAX_NAME_LEN - 1);
    rec.owner_name[MAX_NAME_LEN - 1] = '\0';
    rec.entry_time = slots[idx].entry_time;
    rec.exit_time = exit_time;
    rec.hours = hours;
    rec.rate_per_hour = rate;
    rec.total_charge = total_charge;

    if (!append_history_record(&rec)) {
        printf("  [Error] Checkout aborted because history could not be saved.\n");
        return;
    }

    format_timestamp(rec.entry_time, entry_buf, (int)sizeof(entry_buf));
    format_timestamp(rec.exit_time, exit_buf, (int)sizeof(exit_buf));

    /* Clear slot now that history record is safely written */
    slots[idx].is_occupied = 0;
    slots[idx].ticket_id = 0;
    slots[idx].reg_no[0] = '\0';
    slots[idx].owner_name[0] = '\0';
    slots[idx].entry_time = 0;
    save_slots(slots);

    printf("\n+------------------------------------------+\n");
    printf("|        PARKWISE CHECKOUT RECEIPT         |\n");
    printf("+------------------------------------------+\n");
    printf("| Ticket ID    : PW-%-22d |\n", rec.ticket_id);
    printf("| Slot Freed   : %-25d |\n", rec.slot_no);
    printf("| Vehicle Type : %-25s |\n", rec.vehicle_type);
    printf("| Reg Number   : %-25s |\n", rec.reg_no);
    printf("| Owner Name   : %-25.25s |\n", rec.owner_name);
    printf("| Entry Time   : %-25s |\n", entry_buf);
    printf("| Exit Time    : %-25s |\n", exit_buf);
    printf("| Duration     : %-3d hour(s)               |\n", rec.hours);
    printf("| Rate         : Rs. %-3d / hr              |\n", rec.rate_per_hour);
    printf("| TOTAL CHARGE : Rs. %-21d |\n", rec.total_charge);
    printf("+------------------------------------------+\n");
    printf("|         Thank you! Drive safely.         |\n");
    printf("+------------------------------------------+\n");
}
