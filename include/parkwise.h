#ifndef PARKWISE_H
#define PARKWISE_H

/* Capacity and Pricing Configuration */
#define TOTAL_SLOTS 20
#define CAR_SLOTS 14            /* Slots 1 to 14 are reserved for Cars */
#define BIKE_SLOTS 6            /* Slots 15 to 20 are reserved for Bikes */

#define RATE_CAR_PER_HOUR 30    /* INR per hour for a Car */
#define RATE_BIKE_PER_HOUR 15   /* INR per hour for a Bike */

/* Buffer Sizes */
#define MAX_REG_LEN 20
#define MAX_NAME_LEN 40
#define MAX_TYPE_LEN 10
#define MAX_LINE_LEN 256

/* Limits */
#define MAX_LOGIN_ATTEMPTS 3
#define MAX_MANUAL_HOURS 720    /* 30 days max for manual demo billing */
#define INITIAL_TICKET_ID 1001

/* Persistent File Paths */
#define DATA_DIR "data"
#define SLOTS_FILE "data/slots.txt"
#define HISTORY_FILE "data/history.txt"
#define META_FILE "data/meta.txt"
#define REPORT_FILE "data/occupancy_report.txt"

/* Represents one physical parking slot and its current occupant */
typedef struct {
    int slot_no;
    int is_occupied;
    int ticket_id;
    char reg_no[MAX_REG_LEN];
    char owner_name[MAX_NAME_LEN];
    char vehicle_type[MAX_TYPE_LEN];
    long entry_time;
} ParkingSlot;

/* Represents one completed checkout stored permanently in history.txt */
typedef struct {
    int ticket_id;
    int slot_no;
    char reg_no[MAX_REG_LEN];
    char owner_name[MAX_NAME_LEN];
    char vehicle_type[MAX_TYPE_LEN];
    long entry_time;
    long exit_time;
    int hours;
    int rate_per_hour;
    int total_charge;
} HistoryRecord;

/* utils.c: Safe input and formatting helpers */
void trim_whitespace(char *str);
void to_upper_str(char *str);
int read_line(const char *prompt, char *buffer, int size);
int read_int_in_range(const char *prompt, int min_val, int max_val, int *out_val);
int read_safe_text(const char *prompt, char *buffer, int size);
int read_reg_number(const char *prompt, char *buffer, int size);
void format_timestamp(long epoch_sec, char *buffer, int size);
void press_enter_to_continue(void);

/* auth.c: Admin login */
int admin_login(void);

/* storage.c: File handling */
void ensure_data_dir(void);
void init_default_slots(ParkingSlot slots[TOTAL_SLOTS]);
int load_slots(ParkingSlot slots[TOTAL_SLOTS]);
int save_slots(const ParkingSlot slots[TOTAL_SLOTS]);
int load_next_ticket_id(void);
int save_next_ticket_id(int next_id);
int append_history_record(const HistoryRecord *rec);
int load_history_summary(int *total_checkouts, int *total_revenue,
                         int *car_checkouts, int *bike_checkouts);

/* parking.c: Core parking operations */
int get_rate_for_type(const char *vehicle_type);
int calculate_charge(const char *vehicle_type, int hours);
int find_available_slot(const ParkingSlot slots[TOTAL_SLOTS], const char *vehicle_type);
int find_vehicle_by_reg(const ParkingSlot slots[TOTAL_SLOTS], const char *reg_no);
void display_slot_map(const ParkingSlot slots[TOTAL_SLOTS]);
void display_slot_status(const ParkingSlot slots[TOTAL_SLOTS]);
void print_ticket(const ParkingSlot *slot);
void park_vehicle(ParkingSlot slots[TOTAL_SLOTS], int *next_ticket_id);
void search_vehicle(const ParkingSlot slots[TOTAL_SLOTS]);
void reprint_ticket(const ParkingSlot slots[TOTAL_SLOTS]);
void checkout_vehicle(ParkingSlot slots[TOTAL_SLOTS]);

/* report.c: History and occupancy reports */
void display_parking_history(void);
void generate_occupancy_report(const ParkingSlot slots[TOTAL_SLOTS]);

#endif /* PARKWISE_H */
