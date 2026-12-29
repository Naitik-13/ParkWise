#include <stdio.h>

#include "parkwise.h"

/* Prints the main navigation menu. */
static void show_menu(void) {
    printf("\n==================================================\n");
    printf("              PARKWISE MAIN MENU                  \n");
    printf("==================================================\n");
    printf("  1. Display Total Parking Slots (Map)\n");
    printf("  2. Show Available & Occupied Slots (Details)\n");
    printf("  3. Park a Vehicle\n");
    printf("  4. View / Reprint Parking Ticket\n");
    printf("  5. Search Vehicle by Registration Number\n");
    printf("  6. Remove Vehicle / Checkout & Calculate Bill\n");
    printf("  7. Display Parking History\n");
    printf("  8. Generate Parking Occupancy Report\n");
    printf("  9. Exit\n");
    printf("--------------------------------------------------\n");
}

/* Entry point: authenticates admin, loads saved files, runs menu loop. */
int main(void) {
    ParkingSlot slots[TOTAL_SLOTS];
    int next_ticket_id;
    int choice;

    ensure_data_dir();

    if (!admin_login()) {
        return 1;
    }

    load_slots(slots);
    next_ticket_id = load_next_ticket_id();

    while (1) {
        show_menu();
        if (!read_int_in_range("Enter your choice (1-9): ", 1, 9, &choice)) {
            printf("\nInput stream closed. Saving and exiting ParkWise.\n");
            break;
        }

        switch (choice) {
            case 1:
                display_slot_map(slots);
                break;
            case 2:
                display_slot_status(slots);
                break;
            case 3:
                park_vehicle(slots, &next_ticket_id);
                break;
            case 4:
                reprint_ticket(slots);
                break;
            case 5:
                search_vehicle(slots);
                break;
            case 6:
                checkout_vehicle(slots);
                break;
            case 7:
                display_parking_history();
                break;
            case 8:
                generate_occupancy_report(slots);
                break;
            case 9:
                save_slots(slots);
                save_next_ticket_id(next_ticket_id);
                printf("\nAll records saved. Exiting ParkWise. Goodbye!\n");
                return 0;
            default:
                printf("  [Error] Invalid menu choice.\n");
                break;
        }

        press_enter_to_continue();
    }

    save_slots(slots);
    save_next_ticket_id(next_ticket_id);
    return 0;
}
