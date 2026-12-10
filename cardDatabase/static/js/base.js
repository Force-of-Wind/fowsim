/**
 * Escape a value for safe interpolation into an HTML string (element content or a quoted attribute).
 * Use this whenever user-controlled data (deck names, zone names, usernames, ...) is put into an HTML
 * template string. Prefer building elements with jQuery .text()/.attr()/.val() where practical.
 */
function escapeHtml(value) {
    return String(value == null ? '' : value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

$(function(){
    if (!FOWDB_IS_MOBILE) {
        $('.referenced-card').mouseover(function (event) {
            $(this).find('img').addClass('show-hover');
            $(this).find('.multi-hovered-img').addClass('show-hover');
        });

        $('.referenced-card').mouseout(function (event) {
            $(this).find('img').removeClass('show-hover');
            $(this).find('.multi-hovered-img').removeClass('show-hover');
        });
    }

    /*
    Sets all divs with the data attributes localizable-dt to have the text value equal to the user's timezone
    localizable-dt: an epoch second
     */
    $("[data-localizable-dt]").each(function(i, obj){
        let dt = new Date($(this).data('localizable-dt') * 1000); // JS uses milliseconds, Py uses seconds
        let dt_string = dt.toLocaleString();

        if ($(this).data('date-only')) 
            dt_string = dt.toLocaleDateString();
            
        $(this).text(dt_string);
    });
});